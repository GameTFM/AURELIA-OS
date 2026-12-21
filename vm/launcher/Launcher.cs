// AURELIA OS virtual machine launcher (AURELIA-OS-VM.exe).
//
// Build it with vm/launcher/build-launcher.sh. The build embeds two manifest
// resources in the exe: AureliaPayload.vmlinuz and AureliaPayload.initrd, taken
// from casper/ inside the full AURELIA OS ISO. On first start the exe unpacks
// them to %LOCALAPPDATA%\AURELIA-OS-VM\boot.
//
// The launcher boots the ISO through -kernel/-initrd instead of the ISO's own
// GRUB menu: the El Torito GRUB menu hangs on the Windows QEMU host, the direct
// kernel boot reaches the live desktop.
//
// Supported arguments (all optional):
//   --iso <path>      use this ISO instead of the automatic search
//   --qemu <path>     use this qemu-system-x86_64.exe
//   --display gtk|sdl display backend (default gtk, falls back to sdl)
//   --check <file>    write a readiness report to <file> and exit (no window);
//                     exit code 0 means ISO, QEMU and boot files are ready
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("AURELIA OS VM")]
[assembly: AssemblyDescription("Start the AURELIA OS live image in a local QEMU virtual machine")]
[assembly: AssemblyCompany("GameTFM")]
[assembly: AssemblyProduct("AURELIA OS")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

namespace AureliaVm
{
    static class Launcher
    {
        public const string Append =
            "boot=casper config live-media-path=/casper quiet splash console=ttyS0,115200 " +
            "systemd.show_status=1 username=aurelia hostname=aurelia locale=en_US.UTF-8 keyboard-layouts=us";

        // First match wins. Entries with an "AURELIA-OS\" prefix work when the
        // exe sits next to the repository (for example in Downloads); entries
        // without it work when the exe sits in the repository root.
        public static readonly string[] IsoCandidates = new string[] {
            @"AURELIA-OS\build\ci\artifact\aurelia-1.0-build18.iso",
            @"build\ci\artifact\aurelia-1.0-build18.iso",
            @"AURELIA-OS\build\ci\artifact\aurelia-1.0-build17.iso",
            @"build\ci\artifact\aurelia-1.0-build17.iso",
            @"AURELIA-OS\build\ci\artifact\aurelia-1.0-build16.iso",
            @"build\ci\artifact\aurelia-1.0-build16.iso",
            @"AURELIA-OS\build\ci\artifact\aurelia-1.0-solstice.iso",
            @"build\ci\artifact\aurelia-1.0-solstice.iso",
            @"AURELIA-OS\build\ci\artifact\aurelia-1.0-current.iso",
            @"build\ci\artifact\aurelia-1.0-current.iso",
        };
        static readonly string[] QemuCandidates = new string[] {
            @"qemu\qemu-system-x86_64.exe",
            @"qemu\qemu-system-x86_64w.exe",
            @"AURELIA-OS\toolchain\qemu\qemu-system-x86_64.exe",
            @"AURELIA-OS\toolchain\qemu\qemu-system-x86_64w.exe",
            @"toolchain\qemu\qemu-system-x86_64.exe",
            @"toolchain\qemu\qemu-system-x86_64w.exe",
        };

        public static string BaseDir
        {
            get { return AppDomain.CurrentDomain.BaseDirectory; }
        }

        public static string DataDir
        {
            get
            {
                return Path.Combine(
                    Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AURELIA-OS-VM"),
                    "boot");
            }
        }

        public static string FindIso(string overridePath)
        {
            if (!string.IsNullOrEmpty(overridePath) && File.Exists(overridePath)) return Path.GetFullPath(overridePath);
            string b = BaseDir;
            foreach (string rel in IsoCandidates)
                if (File.Exists(Path.Combine(b, rel))) return Path.GetFullPath(Path.Combine(b, rel));
            try
            {
                string[] found = Directory.GetFiles(b, "aurelia*.iso");
                Array.Sort(found, StringComparer.OrdinalIgnoreCase);
                if (found.Length > 0) return Path.GetFullPath(found[found.Length - 1]);
            }
            catch { }
            return null;
        }

        public static string FindQemu(string overridePath)
        {
            if (!string.IsNullOrEmpty(overridePath) && File.Exists(overridePath)) return Path.GetFullPath(overridePath);
            string b = BaseDir;
            foreach (string rel in QemuCandidates)
                if (File.Exists(Path.Combine(b, rel))) return Path.GetFullPath(Path.Combine(b, rel));
            string path = Environment.GetEnvironmentVariable("PATH") ?? "";
            foreach (string dir in path.Split(';'))
            {
                if (string.IsNullOrWhiteSpace(dir)) continue;
                try
                {
                    string p = Path.Combine(dir.Trim(), "qemu-system-x86_64.exe");
                    if (File.Exists(p)) return Path.GetFullPath(p);
                    p = Path.Combine(dir.Trim(), "qemu-system-x86_64w.exe");
                    if (File.Exists(p)) return Path.GetFullPath(p);
                }
                catch { }
            }
            return null;
        }

        public static string EnsurePayload()
        {
            Directory.CreateDirectory(DataDir);
            Extract("AureliaPayload.vmlinuz", Path.Combine(DataDir, "vmlinuz"));
            Extract("AureliaPayload.initrd", Path.Combine(DataDir, "initrd"));
            return DataDir;
        }

        static void Extract(string resource, string dest)
        {
            using (Stream s = Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
            {
                if (s == null) throw new Exception("The launcher payload is missing: " + resource);
                if (File.Exists(dest) && new FileInfo(dest).Length == s.Length) return;
                string tmp = dest + ".tmp";
                using (FileStream f = File.Create(tmp)) s.CopyTo(f);
                if (File.Exists(dest)) File.Delete(dest);
                File.Move(tmp, dest);
            }
        }

        public static string ShareDir(string qemu)
        {
            string share = Path.Combine(Path.GetDirectoryName(qemu), "share");
            return Directory.Exists(share) ? share : null;
        }

        // WHPX (Windows Hypervisor Platform) is much faster than TCG when the
        // host offers it. Probe with a paused, display-less QEMU: if it is
        // still alive after 1.8 s the accelerator initialised.
        public static bool ProbeAccel(string qemu, string accel)
        {
            try
            {
                string share = ShareDir(qemu);
                string args = "-accel " + accel + " -machine pc -display none -nodefaults -S" +
                    (share != null ? " -L \"" + share + "\"" : "");
                ProcessStartInfo psi = new ProcessStartInfo(qemu, args);
                psi.UseShellExecute = false;
                psi.CreateNoWindow = true;
                psi.RedirectStandardError = true;
                psi.RedirectStandardOutput = true;
                using (Process p = Process.Start(psi))
                {
                    if (p == null) return false;
                    if (p.WaitForExit(1800)) return p.ExitCode == 0;
                    try { p.Kill(); } catch { }
                    return true;
                }
            }
            catch { return false; }
        }

        public static string BuildArgs(string qemu, string iso, string bootDir, string accel, string display)
        {
            StringBuilder sb = new StringBuilder();
            sb.Append("-name \"AURELIA OS\" -machine pc ");
            if (accel == "whpx") sb.Append("-accel whpx ");
            else sb.Append("-accel tcg,thread=multi -cpu max ");
            sb.Append("-m 4096 -smp 4 ");
            sb.Append("-kernel \"" + Path.Combine(bootDir, "vmlinuz") + "\" ");
            sb.Append("-initrd \"" + Path.Combine(bootDir, "initrd") + "\" ");
            sb.Append("-append \"" + Append + "\" ");
            sb.Append("-drive \"file=" + iso + ",media=cdrom,readonly=on\" ");
            sb.Append("-device virtio-vga -display " + display + " ");
            sb.Append("-netdev user,id=net0 -device e1000,netdev=net0 -usb ");
            string share = ShareDir(qemu);
            if (share != null) sb.Append("-L \"" + share + "\" ");
            return sb.ToString().Trim();
        }

        public static string Describe(string isoOverride, string qemuOverride, out bool ok)
        {
            StringBuilder sb = new StringBuilder();
            string iso = FindIso(isoOverride);
            string qemu = FindQemu(qemuOverride);
            sb.AppendLine("Base directory: " + BaseDir);
            sb.AppendLine("ISO: " + (iso ?? "NOT FOUND"));
            if (iso == null) sb.AppendLine("  looked for: " + string.Join("; ", IsoCandidates));
            sb.AppendLine("QEMU: " + (qemu ?? "NOT FOUND"));
            string bootDir = null;
            string err = null;
            try { bootDir = EnsurePayload(); sb.AppendLine("Boot files: " + bootDir); }
            catch (Exception ex) { err = ex.Message; sb.AppendLine("Boot files: FAILED - " + err); }
            if (qemu != null && bootDir != null)
            {
                string accel = ProbeAccel(qemu, "whpx") ? "whpx" : "tcg";
                sb.AppendLine("Acceleration: " + (accel == "whpx" ? "WHPX" : "TCG (software emulation)"));
                sb.AppendLine("Arguments: " + BuildArgs(qemu, iso ?? "<iso>", bootDir, accel, "gtk"));
            }
            ok = iso != null && qemu != null && bootDir != null;
            sb.AppendLine(ok ? "READY" : "NOT READY");
            return sb.ToString();
        }
    }

    class MainForm : Form
    {
        readonly string _display;
        readonly string _isoOverride;
        readonly string _qemuOverride;
        Process _qemuProcess;
        bool _stopRequested;
        string _iso;
        string _qemu;

        readonly Label _info;
        readonly Label _status;
        readonly Button _start;
        readonly Button _stop;

        public MainForm(string display, string isoOverride, string qemuOverride)
        {
            _display = display;
            _isoOverride = isoOverride;
            _qemuOverride = qemuOverride;

            Text = "AURELIA OS - Virtual machine";
            ClientSize = new Size(640, 430);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(11, 14, 19);
            ForeColor = Color.FromArgb(235, 238, 242);
            Font = new Font("Segoe UI", 9.5f);

            Label title = new Label();
            title.Text = "AURELIA OS";
            title.Font = new Font("Georgia", 26f, FontStyle.Bold);
            title.ForeColor = Color.FromArgb(217, 179, 108);
            title.AutoSize = true;
            title.Location = new Point(28, 22);
            Controls.Add(title);

            Label sub = new Label();
            sub.Text = "Virtual machine launcher";
            sub.Font = new Font("Segoe UI", 10f);
            sub.ForeColor = Color.FromArgb(160, 168, 178);
            sub.AutoSize = true;
            sub.Location = new Point(31, 80);
            Controls.Add(sub);

            Label desc = new Label();
            desc.Text = "This starts the AURELIA OS live image (build 18, Ubuntu 26.04 and KDE Plasma 6)\r\n" +
                "in a window on this PC. Nothing on Windows is changed and nothing is installed.\r\n" +
                "The live session signs in automatically as \"aurelia\".";
            desc.AutoSize = false;
            desc.Size = new Size(580, 62);
            desc.Location = new Point(31, 112);
            desc.ForeColor = Color.FromArgb(205, 211, 220);
            Controls.Add(desc);

            _info = new Label();
            _info.AutoSize = false;
            _info.Size = new Size(580, 86);
            _info.Location = new Point(31, 182);
            _info.ForeColor = Color.FromArgb(160, 168, 178);
            Controls.Add(_info);

            _status = new Label();
            _status.AutoSize = false;
            _status.Size = new Size(580, 46);
            _status.Location = new Point(31, 272);
            _status.ForeColor = Color.FromArgb(235, 238, 242);
            Controls.Add(_status);

            _start = new Button();
            _start.Text = "Start AURELIA OS";
            _start.FlatStyle = FlatStyle.Flat;
            _start.FlatAppearance.BorderSize = 0;
            _start.BackColor = Color.FromArgb(217, 179, 108);
            _start.ForeColor = Color.FromArgb(11, 14, 19);
            _start.Font = new Font("Segoe UI", 11f, FontStyle.Bold);
            _start.Size = new Size(220, 46);
            _start.Location = new Point(31, 350);
            _start.Cursor = Cursors.Hand;
            _start.Click += OnStart;
            Controls.Add(_start);

            _stop = new Button();
            _stop.Text = "Stop the virtual machine";
            _stop.FlatStyle = FlatStyle.Flat;
            _stop.FlatAppearance.BorderColor = Color.FromArgb(70, 78, 90);
            _stop.BackColor = Color.FromArgb(22, 27, 35);
            _stop.ForeColor = Color.FromArgb(205, 211, 220);
            _stop.Font = new Font("Segoe UI", 10f);
            _stop.Size = new Size(210, 46);
            _stop.Location = new Point(265, 350);
            _stop.Enabled = false;
            _stop.Click += OnStop;
            Controls.Add(_stop);

            RefreshInfo();
        }

        void RefreshInfo()
        {
            _iso = Launcher.FindIso(_isoOverride);
            _qemu = Launcher.FindQemu(_qemuOverride);
            StringBuilder sb = new StringBuilder();
            sb.AppendLine("ISO:   " + (_iso ?? "not found"));
            sb.AppendLine("QEMU:  " + (_qemu ?? "not found"));
            if (_iso == null)
                sb.AppendLine("Put the AURELIA OS ISO here: " + Path.Combine(Launcher.BaseDir, @"AURELIA-OS\build\ci\artifact\"));
            if (_qemu == null)
                sb.AppendLine("QEMU was not found in the AURELIA-OS\\toolchain\\qemu folder or on PATH.");
            _info.Text = sb.ToString().TrimEnd();
            if (_iso == null || _qemu == null)
            {
                _start.Enabled = false;
                _status.Text = "The virtual machine cannot start until the missing file is available.";
            }
            else
            {
                _status.Text = "Ready. Press Start AURELIA OS to open the live desktop in a separate window.";
            }
        }

        void OnStart(object sender, EventArgs e)
        {
            _start.Enabled = false;
            _status.Text = "Preparing the boot files...";
            _status.Refresh();
            Application.DoEvents();
            try
            {
                string bootDir = Launcher.EnsurePayload();
                _status.Text = "Checking hardware acceleration...";
                _status.Refresh();
                Application.DoEvents();
                string accel = Launcher.ProbeAccel(_qemu, "whpx") ? "whpx" : "tcg";
                string usedDisplay = _display;
                Process p = TryLaunch(bootDir, accel, usedDisplay);
                if (p == null && usedDisplay == "gtk")
                {
                    usedDisplay = "sdl";
                    p = TryLaunch(bootDir, accel, usedDisplay);
                }
                if (p == null)
                {
                    _status.Text = "AURELIA OS could not be started. QEMU did not keep running.";
                    _start.Enabled = true;
                    return;
                }
                _qemuProcess = p;
                _stop.Enabled = true;
                _status.Text = "AURELIA OS is running in another window (" +
                    (accel == "whpx" ? "WHPX" : "software emulation, slow") + ", display " + usedDisplay + ").\r\n" +
                    "Close the QEMU window or press Stop to power it off.";
            }
            catch (Exception ex)
            {
                _status.Text = "AURELIA OS could not be started: " + ex.Message;
                _start.Enabled = true;
            }
        }

        Process TryLaunch(string bootDir, string accel, string display)
        {
            string args = Launcher.BuildArgs(_qemu, _iso, bootDir, accel, display);
            ProcessStartInfo psi = new ProcessStartInfo(_qemu, args);
            psi.UseShellExecute = false;
            psi.WorkingDirectory = Path.GetDirectoryName(_qemu);
            Process p = Process.Start(psi);
            if (p == null) return null;
            if (p.WaitForExit(2500))
            {
                return null;
            }
            p.EnableRaisingEvents = true;
            p.Exited += OnQemuExited;
            return p;
        }

        void OnQemuExited(object sender, EventArgs e)
        {
            try
            {
                if (IsDisposed) return;
                BeginInvoke((MethodInvoker)delegate
                {
                    Process p = sender as Process;
                    int code = -1;
                    try { if (p != null) code = p.ExitCode; } catch { }
                    _qemuProcess = null;
                    _stop.Enabled = false;
                    _start.Enabled = _iso != null && _qemu != null;
                    _status.Text = _stopRequested
                        ? "AURELIA OS stopped."
                        : "AURELIA OS stopped (QEMU exit code " + code + ").";
                    _stopRequested = false;
                });
            }
            catch { }
        }

        void OnStop(object sender, EventArgs e)
        {
            Process p = _qemuProcess;
            if (p == null) return;
            _stopRequested = true;
            try { if (!p.HasExited) p.Kill(); } catch { }
        }
    }

    static class Program
    {
        [STAThread]
        static int Main(string[] args)
        {
            string display = "gtk";
            string iso = null;
            string qemu = null;
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--display" && i + 1 < args.Length) display = args[++i];
                else if (args[i] == "--iso" && i + 1 < args.Length) iso = args[++i];
                else if (args[i] == "--qemu" && i + 1 < args.Length) qemu = args[++i];
                else if (args[i] == "--check" && i + 1 < args.Length)
                {
                    bool ok;
                    string report = Launcher.Describe(iso, qemu, out ok);
                    File.WriteAllText(args[++i], report, Encoding.UTF8);
                    return ok ? 0 : 1;
                }
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new MainForm(display, iso, qemu));
            return 0;
        }
    }
}
