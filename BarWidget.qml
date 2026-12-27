pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as Controls
import QtQuick.Dialogs as Dialogs
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import qs.Commons as Commons
import qs.Ui

Panel {
  id: root
  moduleName: "narmatoff.amneziawg"
  ipcTarget: root.moduleName
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  readonly property string backend: "/usr/bin/omarchy-amneziawg"
  readonly property var names: /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}$/
  readonly property var profileStates: ["inactive", "active", "activating", "deactivating", "reloading", "external", "failed"]
  property var profiles: []
  property string selectedName: ""
  readonly property var selected: profiles.find(profile => profile.name === selectedName) || null
  readonly property bool connected: profiles.some(profile => profile.status === "active" || profile.status === "external")
  readonly property bool canEdit: selected !== null && (selected.status === "inactive" || selected.status === "failed")
  readonly property bool ready: initialized && statusError === ""
  readonly property bool needsSetup: ["error.setup", "error.session", "error.storage"].includes(statusError)
  property bool initialized: false
  property string statusError: ""
  property string actionError: ""
  property string form: ""
  property string targetName: ""
  property string draftName: ""
  property string fileUrl: ""
  property string requestedVerb: ""
  readonly property bool busy: action.running
  readonly property var popupColors: Commons.Color.popups
  readonly property var fontTokens: Commons.Style.font
  readonly property color color: popupColors.text
  readonly property color secondary: Qt.darker(color, 1.33)
  readonly property var networkDevices: Networking.devices ? Networking.devices.values : []

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  function refresh() {
    if (!scan.running && !busy) scan.running = true
  }

  function setupBackend() {
    const url = Qt.resolvedUrl("setup/install-backend.sh").toString()
    if (!url.startsWith("file:///")) return
    const path = decodeURIComponent(url.slice("file://".length))
    root.close()
    Quickshell.execDetached([
      "omarchy", "launch", "or", "focus", "tui", "--app-id=org.omarchy.amneziawg.setup",
      "--title=" + strings.t("setup"), "/usr/bin/bash", path, strings.language
    ])
  }

  function response(raw) {
    try { return JSON.parse(raw) || {} }
    catch (_) { return {} }
  }

  function acceptStatus(raw, exitCode) {
    const result = response(raw)
    initialized = true
    if (exitCode !== 0 || !Array.isArray(result.profiles)) {
      statusError = exitCode === 127 ? "error.setup"
        : result.error === "auth" ? "error.session" : errorKey(result.error)
      profiles = []
      return
    }
    statusError = ""
    const next = result.profiles.slice(0, 256).filter(p => p && typeof p.name === "string"
      && names.test(p.name) && !p.name.endsWith("\n") && profileStates.includes(p.status))
    if (JSON.stringify(next) !== JSON.stringify(profiles)) profiles = next
    if (!selected) selectedName = next.length ? next[0].name : ""
  }

  function errorKey(value) {
    const allowed = ["auth", "backend", "busy", "dns_address", "exists", "external", "invalid_config",
      "invalid_file", "invalid_name", "invalid_request", "missing", "profile_active", "route_conflict",
      "start_failed", "stop_failed", "storage", "unsafe_config", "unsupported_directive"]
    return "error." + (allowed.includes(value) ? value : "backend")
  }

  function clearForm() {
    form = ""
    fileUrl = ""
    targetName = ""
    draftName = ""
  }

  function pick(verb) {
    picker.title = strings.t(verb === "import" ? "pickerImport" : "pickerReplace")
    requestedVerb = verb
    targetName = verb === "replace" ? selectedName : ""
    actionError = ""
    picker.open()
  }

  function picked(url) {
    fileUrl = String(url)
    form = requestedVerb
    if (form === "import") {
      let basename = fileUrl.slice(fileUrl.lastIndexOf("/") + 1)
      try { basename = decodeURIComponent(basename) } catch (_) {}
      draftName = basename.replace(/\.conf$/i, "").replace(/[^A-Za-z0-9_.-]+/g, "-")
        .replace(/^[.-]+/, "").slice(0, 15) || "awg"
    }
  }

  function execute(channel, verb, name, url) {
    if (busy) return
    actionError = ""
    action.command = ["/usr/bin/timeout", "180s", backend, channel, verb, name]
    if (url) action.command = action.command.concat([url])
    action.running = true
  }

  function toggleSelected() {
    if (!ready || !selected || busy) return
    if (selected.status === "active") execute("access", "stop", selectedName, "")
    else if (canEdit) execute("access", "start", selectedName, "")
  }

  function moveSelection(step, list) {
    if (!profiles.length || form !== "") return
    const index = profiles.findIndex(profile => profile.name === selectedName)
    const next = Math.max(0, Math.min(profiles.length - 1, index + step))
    selectedName = profiles[next].name
    list.positionViewAtIndex(next, ListView.Contain)
  }

  Component.onCompleted: if (bar) Qt.callLater(root.refresh)
  onNetworkDevicesChanged: if (bar) networkUpdate.restart()
  onOpenedChanged: {
    if (opened) refresh()
    else if (!busy && !picker.visible) clearForm()
  }

  Timer { id: networkUpdate; interval: 650; onTriggered: root.refresh() }
  Timer { interval: 5000; repeat: true; running: root.opened; onTriggered: root.refresh() }

  Process {
    id: scan
    command: ["/usr/bin/timeout", "8s", root.backend, "access", "status"]
    stdout: StdioCollector { id: statusOutput }
    stderr: StdioCollector {}
    onExited: function(exitCode) { root.acceptStatus(statusOutput.text, exitCode) }
  }

  Process {
    id: action
    stdout: StdioCollector { id: actionOutput }
    stderr: StdioCollector {}
    onExited: function(exitCode) {
      if (exitCode === 0) {
        if (root.form === "import") root.selectedName = root.draftName
        root.clearForm()
      } else {
        root.actionError = root.errorKey(root.response(actionOutput.text).error)
      }
      Qt.callLater(root.refresh)
    }
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.connected ? "\u{F0565}" : "\u{F0499}"
    active: root.connected
    activeColor: Commons.Color.accent
    tooltipText: strings.t(root.connected ? "tooltipActive" : "tooltip")
    onPressed: function(mouseButton) { if (mouseButton === Qt.LeftButton) root.toggle() }
  }

  Dialogs.FileDialog {
    id: picker
    parentWindow: panel.loadedContent ? panel.loadedContent.Window.window : null
    nameFilters: [strings.t("fileFilter")]
    onAccepted: root.picked(selectedFile)
    onRejected: root.clearForm()
  }

  component Label: Text {
    textFormat: Text.PlainText
    color: root.color
    font.family: root.fontTokens.family
    font.pixelSize: root.fontTokens.body
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    bar: root.bar
    owner: root
    open: root.opened
    popoutSwitching: root.popoutSwitching
    popoutSwitchClosing: root.popoutSwitchClosing
    yielding: picker.visible || (root.busy && root.form !== "")
    focusTarget: loadedContent
    contentWidth: fittedContentWidth(Commons.Style.space(340))
    contentHeight: fittedContentHeight(loadedContentHeight)

    content: Component {
      FocusScope {
        implicitHeight: column.implicitHeight
        Keys.onEscapePressed: {
          if (root.form !== "" && !root.busy) root.clearForm()
          else root.close()
        }
        Keys.onUpPressed: root.moveSelection(-1, profilesList)
        Keys.onDownPressed: root.moveSelection(1, profilesList)
        Keys.onReturnPressed: if (root.form === "") root.toggleSelected()
        Keys.onEnterPressed: if (root.form === "") root.toggleSelected()

        ColumnLayout {
          id: column
          width: parent.width
          spacing: Commons.Style.space(9)

          RowLayout {
            Layout.fillWidth: true

            Label {
              Layout.fillWidth: true
              text: "AmneziaWG"
              font.bold: true
              font.pixelSize: root.fontTokens.title
            }
            Button {
              visible: root.ready
              text: strings.t("import")
              iconText: "\u{F0415}"
              focusable: true
              bordered: true
              enabled: root.ready && !root.busy && root.form === ""
              onClicked: root.pick("import")
            }
            Button {
              visible: root.ready
              enabled: !root.busy && root.form === ""
              iconText: "\u{F0493}"
              tooltipText: strings.t("setup")
              Accessible.name: tooltipText
              focusable: true
              onClicked: root.setupBackend()
            }
          }

          PanelSectionHeader {
            visible: root.profiles.length > 0
            foreground: root.color
            text: strings.t("profiles")
          }

          Label {
            Layout.fillWidth: true
            visible: root.profiles.length === 0 && root.statusError === ""
            color: root.secondary
            text: strings.t(root.initialized ? "empty" : "loading")
            wrapMode: Text.Wrap
          }

          ListView {
            id: profilesList
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(root.profiles.length, 4) * Commons.Style.space(48)
            visible: root.profiles.length > 0
            clip: true
            model: root.profiles
            enabled: root.form === ""
            Controls.ScrollBar.vertical: Controls.ScrollBar {}

            delegate: Rectangle {
              id: profileRow
              required property var modelData
              readonly property bool chosen: root.selectedName === modelData.name
              width: ListView.view.width
              height: Commons.Style.space(48)
              radius: Commons.Style.cornerRadius
              color: Commons.Style.controlFill(false, chosen || mouse.containsMouse, root.color, Commons.Color.accent)
              Accessible.role: Accessible.ListItem
              Accessible.name: modelData.name
              Accessible.description: strings.t("status." + modelData.status)

              RowLayout {
                anchors.fill: parent
                anchors.leftMargin: Commons.Style.space(9)
                anchors.rightMargin: Commons.Style.space(10)
                spacing: Commons.Style.space(10)

                Label {
                  text: profileRow.modelData.status === "active" ? "\u{F0565}" : "\u{F0499}"
                  color: profileRow.modelData.status === "active" ? Commons.Color.accent : root.secondary
                  font.pixelSize: root.fontTokens.icon
                }
                ColumnLayout {
                  Layout.fillWidth: true
                  spacing: Commons.Style.space(2)

                  Label {
                    Layout.fillWidth: true
                    text: profileRow.modelData.name
                    font.bold: profileRow.chosen
                    elide: Text.ElideRight
                  }
                  Label {
                    Layout.fillWidth: true
                    text: strings.t("status." + profileRow.modelData.status)
                    color: root.secondary
                    font.pixelSize: root.fontTokens.caption
                    elide: Text.ElideRight
                  }
                }
              }

              MouseArea {
                id: mouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: root.selectedName = profileRow.modelData.name
              }
            }
          }

          RowLayout {
            Layout.fillWidth: true
            visible: root.selected !== null && root.form === ""

            Button {
              text: strings.t(root.selected && root.selected.status === "active" ? "disconnect" : "connect")
              visible: root.canEdit || (root.selected !== null && root.selected.status === "active")
              enabled: !root.busy
              focusable: true
              bordered: true
              selected: true
              onClicked: root.toggleSelected()
            }
            Item { Layout.fillWidth: true }
            Button {
              text: strings.t("replace")
              visible: root.canEdit
              enabled: !root.busy
              focusable: true
              onClicked: root.pick("replace")
            }
            Button {
              text: strings.t("remove")
              visible: root.canEdit
              enabled: !root.busy
              focusable: true
              onClicked: {
                root.actionError = ""
                root.targetName = root.selectedName
                root.form = "remove"
              }
            }
          }

          Label {
            Layout.fillWidth: true
            visible: root.form !== ""
            text: root.form === "import" ? strings.t("profileName")
              : strings.t(root.form === "remove" ? "removing" : "replacing").arg(root.targetName)
            wrapMode: Text.Wrap
          }

          TextField {
            Layout.fillWidth: true
            visible: root.form === "import"
            enabled: !root.busy
            text: root.draftName
            maximumLength: 15
            selectByMouse: true
            Accessible.name: strings.t("profileName")
            onTextEdited: root.draftName = text
            onVisibleChanged: if (visible) Qt.callLater(forceActiveFocus)
            onAccepted: if (root.names.test(text)) root.execute("edit", "import", text, root.fileUrl)
          }

          Label {
            Layout.fillWidth: true
            visible: root.form === "import"
            color: root.secondary
            font.pixelSize: root.fontTokens.caption
            text: strings.t("nameHint")
            wrapMode: Text.Wrap
          }

          RowLayout {
            Layout.fillWidth: true
            visible: root.form !== ""
            Item { Layout.fillWidth: true }
            Button {
              focusable: true
              text: strings.t("cancel")
              enabled: !root.busy
              onClicked: { root.actionError = ""; root.clearForm() }
            }
            Button {
              focusable: true
              bordered: true
              selected: true
              enabled: !root.busy && (root.form !== "import" || root.names.test(root.draftName))
              text: root.form !== "" ? strings.t(root.form) : ""
              onClicked: root.execute("edit", root.form,
                root.form === "import" ? root.draftName : root.targetName, root.fileUrl)
            }
          }

          Label {
            Layout.fillWidth: true
            visible: root.busy || root.statusError !== "" || root.actionError !== ""
            text: root.busy ? strings.t("applying")
              : strings.t(root.actionError || root.statusError || "error.backend")
            color: root.busy ? root.secondary : Commons.Color.urgent
            wrapMode: Text.Wrap
          }

          RowLayout {
            Layout.fillWidth: true
            visible: root.statusError !== ""

            Button {
              visible: root.needsSetup
              enabled: !root.busy
              focusable: true
              bordered: true
              selected: true
              text: strings.t("setup")
              onClicked: root.setupBackend()
            }
            Button {
              enabled: !scan.running && !root.busy
              focusable: true
              text: strings.t("retry")
              onClicked: root.refresh()
            }
          }
        }
      }
    }
  }
}
