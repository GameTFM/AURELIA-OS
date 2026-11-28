// AURELIA OS first-login Plasma layout.
//
// Composition follows the reference home screens: a slim top bar with the
// launcher, menu and tray; one centred weekday/time headline on the desktop; a
// floating dock at the bottom edge; now-playing at the bottom right.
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

// Order matters. The desktop widgets are placed first and the panels last:
// Plasma 6.5-6.6 could drop a scripted panel when desktop widgets were added
// in the same pass (KDE 512005), which is exactly what a desktop with its
// widgets but no bar or dock looked like. Creating the panels last keeps them.

// Wallpaper and desktop composition.
var desktop = desktops()[0];
desktop.wallpaperPlugin = "org.kde.image";
desktop.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
desktop.writeConfig("Image", "file:///usr/share/wallpapers/AureliaSolstice/contents/images/3840x2160.png");

// Weekday / date / time headline, centred in the upper half.
var clockWidth = Math.max(520, Math.round(screen.width * 0.56));
var clockHeight = Math.round(clockWidth * 0.42);
desktop.addWidget("org.aurelia.clock",
    Math.round((screen.width - clockWidth) / 2),
    Math.round(screen.height * 0.15),
    clockWidth,
    clockHeight);

// Calendar card, bottom left.
var calendarWidth = Math.max(250, Math.round(screen.width * 0.185));
var calendarHeight = Math.round(calendarWidth * 1.02);
desktop.addWidget("org.aurelia.calendar",
    Math.round(screen.width * 0.025),
    Math.round(screen.height * 0.58),
    calendarWidth,
    calendarHeight);

// Now playing, bottom right. This is a real KDE widget: it stays empty until a
// media player is actually running, which is honest rather than a placeholder.
var mediaWidth = Math.max(250, Math.round(screen.width * 0.21));
var mediaHeight = Math.max(92, Math.round(screen.height * 0.11));
desktop.addWidget("org.kde.plasma.mediacontroller",
    Math.round(screen.width - mediaWidth - screen.width * 0.025),
    Math.round(screen.height - mediaHeight - screen.height * 0.11),
    mediaWidth,
    mediaHeight);

// Top information bar.
var top = new Panel;
top.location = "top";
top.height = Math.max(28, Math.round(screen.height * 0.032));
top.hiding = "none";
safeSet(top, "alignment", "left");
safeSet(top, "lengthMode", "fill");
safeSet(top, "opacity", "adaptive");

var topLauncher = top.addWidget("org.kde.plasma.kickoff");
topLauncher.currentConfigGroup = ["Configuration", "General"];
topLauncher.writeConfig("icon", "aurelia-logo");
topLauncher.writeConfig("favoritesDisplay", 0);

top.addWidget("org.kde.plasma.appmenu");

var topSpacer = top.addWidget("org.kde.plasma.panelspacer");
topSpacer.currentConfigGroup = ["Configuration", "General"];
topSpacer.writeConfig("expanding", true);

top.addWidget("org.kde.plasma.systemtray");
var topClock = top.addWidget("org.kde.plasma.digitalclock");
topClock.currentConfigGroup = ["Configuration", "Appearance"];
topClock.writeConfig("showDate", false);
topClock.writeConfig("showSeconds", false);

// Centred floating dock along the bottom edge.
var dock = new Panel;
dock.location = "bottom";
dock.height = Math.max(44, Math.round(screen.height * 0.062));
dock.hiding = "none";
safeSet(dock, "alignment", "center");
safeSet(dock, "lengthMode", "fit");
safeSet(dock, "floating", true);
safeSet(dock, "opacity", "adaptive");

var launcher = dock.addWidget("org.kde.plasma.kickoff");
launcher.currentConfigGroup = ["Configuration", "General"];
launcher.writeConfig("icon", "aurelia-logo");
launcher.writeConfig("applicationsDisplay", 0);
launcher.writeConfig("favoritesDisplay", 0);
launcher.writeConfig("favorites", [
    "org.kde.dolphin.desktop",
    "org.kde.konsole.desktop",
    "org.kde.kate.desktop",
    "org.kde.gwenview.desktop",
    "org.kde.kcalc.desktop",
    "org.kde.ark.desktop",
    "systemsettings.desktop",
    "org.kde.discover.desktop",
    "apex.desktop",
    "aurelia-backup.desktop",
    "aurelia-migration.desktop",
    "org.kde.kclock.desktop",
    "org.kde.haruna.desktop",
    "org.kde.kamoso.desktop",
    "org.kde.korganizer.desktop",
    "org.kde.elisa.desktop",
    "org.kde.plasma-systemmonitor.desktop"
]);

var tasks = dock.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["Configuration", "General"];
tasks.writeConfig("launchers", [
    "applications:org.kde.dolphin.desktop",
    "applications:org.kde.konsole.desktop",
    "applications:org.kde.kate.desktop",
    "applications:org.kde.gwenview.desktop",
    "applications:org.kde.kcalc.desktop",
    "applications:org.kde.ark.desktop",
    "applications:systemsettings.desktop",
    "applications:org.kde.discover.desktop",
    "applications:apex.desktop",
    "applications:org.kde.kclock.desktop",
    "applications:org.kde.haruna.desktop",
    "applications:org.kde.kamoso.desktop",
    "applications:org.kde.korganizer.desktop",
    "applications:org.kde.elisa.desktop",
    "applications:org.kde.plasma-systemmonitor.desktop"
]);
tasks.writeConfig("showOnlyMinimized", false);
tasks.writeConfig("indicateAudioStreams", false);

// Deliberately no Weather, Notes or System Monitor card on a fresh desktop:
// Weather and System Monitor render as empty frames until the user picks a
// location or configures sensors. All three are installed and can be added
// from the widget explorer.
