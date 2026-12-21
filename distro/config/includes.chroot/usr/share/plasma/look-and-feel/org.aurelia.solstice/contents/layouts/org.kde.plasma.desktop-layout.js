// AURELIA OS first-login Plasma layout.
//
// A familiar desktop: a plain wallpaper and one full-width taskbar along the
// bottom edge. The bar holds a Start-style launcher, pinned and running app
// icons, the system tray, the clock with the date, and a Show Desktop strip -
// the same arrangement a Windows user already knows.
//
// Every optional panel property is written through safeSet(): a property that
// this Plasma version does not expose must not abort the rest of the layout,
// which is what a silent panel-less desktop looked like earlier.

var plasma = getApiVersion(1);
var screen = { x: 0, y: 0, width: 1920, height: 1080 };
try {
    screen = screenGeometry(0);
} catch (error) {
    console.log("AURELIA layout: using 1920x1080 fallback");
}

function safeSet(object, name, value) {
    try {
        object[name] = value;
    } catch (error) {
        print("AURELIA layout: " + name + " is not available (" + error + ")");
    }
}

// The taskbar is created last on purpose: Plasma 6.5-6.6 could drop a scripted
// panel when desktop widgets were added in the same pass (KDE 512005).

// Plain wallpaper on the desktop. No widgets are placed on it.
var desktop = desktops()[0];
desktop.wallpaperPlugin = "org.kde.image";
desktop.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
desktop.writeConfig("Image", "file:///usr/share/wallpapers/AureliaSolstice/contents/images/3840x2160.png");

// Full-width taskbar along the bottom edge.
var bar = new Panel;
bar.location = "bottom";
bar.height = Math.max(40, Math.round(screen.height * 0.044));
bar.hiding = "none";
safeSet(bar, "alignment", "left");
safeSet(bar, "lengthMode", "fill");
safeSet(bar, "floating", false);
safeSet(bar, "opacity", "opaque");

// Start button: the AURELIA mark, with the application menu on click.
var start = bar.addWidget("org.kde.plasma.kickoff");
start.currentConfigGroup = ["Configuration", "General"];
start.writeConfig("icon", "aurelia-logo");
start.writeConfig("applicationsDisplay", 0);
start.writeConfig("favoritesDisplay", 0);
start.writeConfig("favorites", [
    "org.kde.dolphin.desktop",
    "org.kde.konsole.desktop",
    "org.kde.kate.desktop",
    "org.kde.gwenview.desktop",
    "apex.desktop",
    "org.kde.discover.desktop",
    "systemsettings.desktop",
    "org.kde.kcalc.desktop",
    "org.kde.ark.desktop",
    "org.kde.kclock.desktop",
    "org.kde.haruna.desktop",
    "org.kde.kamoso.desktop",
    "org.kde.korganizer.desktop",
    "org.kde.elisa.desktop",
    "org.kde.plasma-systemmonitor.desktop",
    "aurelia-backup.desktop",
    "aurelia-migration.desktop"
]);

// Pinned and running applications, the taskbar buttons.
var tasks = bar.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["Configuration", "General"];
tasks.writeConfig("launchers", [
    "applications:org.kde.dolphin.desktop",
    "applications:org.kde.konsole.desktop",
    "applications:org.kde.kate.desktop",
    "applications:org.kde.gwenview.desktop",
    "applications:apex.desktop",
    "applications:org.kde.discover.desktop",
    "applications:systemsettings.desktop",
    "applications:org.kde.plasma-systemmonitor.desktop"
]);
tasks.writeConfig("showOnlyMinimized", false);
tasks.writeConfig("indicateAudioStreams", false);

// Push the tray and the clock to the right end of the bar.
var spacer = bar.addWidget("org.kde.plasma.panelspacer");
spacer.currentConfigGroup = ["Configuration", "General"];
spacer.writeConfig("expanding", true);

bar.addWidget("org.kde.plasma.systemtray");

// Time on the first line, date below it, like the Windows taskbar clock.
var clock = bar.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Configuration", "Appearance"];
clock.writeConfig("showDate", true);
clock.writeConfig("showSeconds", false);

bar.addWidget("org.kde.plasma.showdesktop");
