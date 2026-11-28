import QtQuick
import org.kde.plasma.plasmoid
import org.kde.kirigami as Kirigami

// Desktop clock styled after the reference home screens: the weekday is the
// headline, the date sits under it in small caps, and the time is held in a
// hairline pill on a rule that crosses the widget.
PlasmoidItem {
    id: root
    preferredRepresentation: fullRepresentation
    implicitWidth: Kirigami.Units.gridUnit * 44
    implicitHeight: Kirigami.Units.gridUnit * 20

    property date now: new Date()
    readonly property bool use12h: Qt.locale().timeFormat(Locale.ShortFormat).indexOf("AP") !== -1
    readonly property string timeText: {
        if (root.use12h) {
            var h = root.now.getHours() % 12;
            if (h === 0) { h = 12; }
            return h + ":" + two(root.now.getMinutes()) + " " + (root.now.getHours() < 12 ? "AM" : "PM");
        }
        return two(root.now.getHours()) + ":" + two(root.now.getMinutes());
    }
    readonly property string weekdayText: Qt.locale().dayName(root.now.getDay(), Locale.LongFormat).toUpperCase()
    readonly property string dateText: root.now.getDate() + " "
        + Qt.locale().monthName(root.now.getMonth(), Locale.LongFormat).toUpperCase() + ", "
        + root.now.getFullYear()

    function two(value) {
        return value < 10 ? "0" + value : "" + value;
    }

    Timer {
        interval: 1000
        running: true
        repeat: true
        onTriggered: root.now = new Date()
    }

    fullRepresentation: Item {
        id: page
        implicitWidth: root.implicitWidth
        implicitHeight: root.implicitHeight

        readonly property int daySize: Math.max(28, Math.min(Math.round(height * 0.30), Math.round(width * 0.10)))
        readonly property int timeSize: Math.max(20, Math.min(Math.round(height * 0.24), Math.round(width * 0.075)))

        Column {
            anchors.centerIn: parent
            width: parent.width
            spacing: Math.max(4, Math.round(page.height * 0.02))

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.weekdayText
                color: "#FFFFFF"
                opacity: 0.94
                font.family: "Playfair Display"
                font.weight: Font.Light
                font.pixelSize: page.daySize
                font.letterSpacing: Math.round(page.daySize * 0.20)
            }

            Text {
                anchors.horizontalCenter: parent.horizontalCenter
                text: root.dateText
                color: "#E4DFD5"
                opacity: 0.82
                font.family: "Inter"
                font.weight: Font.Light
                font.pixelSize: Math.max(10, Math.round(page.height * 0.055))
                font.letterSpacing: 4
            }

            // Hairline rule with the time pill sitting on it, as on the
            // reference screens.
            Item {
                id: rule
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.round(parent.width * 0.62)
                height: page.timeSize + 18

                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: parent.left
                    anchors.right: parent.right
                    height: 1
                    color: "#D6B878"
                    opacity: 0.30
                }

                Rectangle {
                    anchors.centerIn: parent
                    width: timeLabel.implicitWidth + 34
                    height: page.timeSize + 12
                    radius: height / 2
                    color: "#33000000"
                    border.width: 1
                    border.color: "#66D6B878"

                    Text {
                        id: timeLabel
                        anchors.centerIn: parent
                        text: root.timeText
                        color: "#FFFFFF"
                        font.family: "Playfair Display"
                        font.pixelSize: page.timeSize
                    }
                }
            }
        }
    }
}
