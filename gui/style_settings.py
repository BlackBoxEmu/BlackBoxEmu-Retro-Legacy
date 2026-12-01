"""Settings-panel QSS plus lazy, page-scoped stylesheet builders."""

import re

SETTINGS_QSS = r"""
/* ===== BlackBoxEmu Settings panel: same theme as left navigation ===== */
/* V1.6 tab strip: the frame/base behind the rounded tabs is fully removed.
   This prevents the old accent line and tiny corner dots from showing through
   between tabs. */
QTabWidget#SettingsTabs {
    background: transparent;
    border: none;
    padding: 0px;
    margin: 0px;
}
QTabWidget#SettingsTabs::pane {
    background: transparent;
    border: 0px;
    padding: 0px;
    margin: 0px;
    top: 0px;
}
QTabWidget#SettingsTabs > QWidget {
    border: none;
}
#SettingsTabs QTabBar {
    background: transparent;
    border: 0px;
    padding: 0px;
    margin: 0px;
    outline: none;
    spacing: 0px;
    border-top: none;
    border-bottom: none;
}
#SettingsTabs QTabBar:focus {
    outline: none;
}
#SettingsTabs QTabBar::tab {
    min-width: 0px;
    min-height: 26px;
    max-height: 26px;
    padding: 0px 8px;
    /* Exact 3px visual gap between neighbouring tabs. */
    margin: 0px 3px 0px 0px;
    border-radius: 7px;
    font-weight: bold;
}

/* No hidden pane/frame is allowed to bleed into tab gaps. */
#SettingsTabs::pane {
    background: transparent;
    border: 0px;
    padding: 0px;
    margin: 0px;
}
#SettingsPage, #SettingsPage > QWidget {
    background: transparent;
    color: inherit;
}
#SettingsPage QGroupBox {
    background-color: rgba(0,0,0,35);
    border-radius: 9px;
    padding: 10px 8px 3px 8px;
}
#SettingsPage QLabel { background: transparent; }
#SettingsPage QComboBox {
    min-height: 18px;
    border-radius: 5px;
    padding: 2px 8px;
}
#SettingsPage QLineEdit {
    min-height: 28px;
    border-radius: 5px;
    padding: 2px 8px;
}
#SettingsPage QCheckBox {
    spacing: 7px;
    min-height: 24px;
}

/* Compact neon ToggleSwitch widgets. Rendering of the track/thumb is handled
   by ToggleSwitch.paintEvent so the same control responds identically to
   mouse, keyboard and gamepad activation. */
#SettingsPage QCheckBox#ToggleSwitch {
    background: transparent;
    border: none;
    spacing: 0px;
    min-height: 26px;
    padding: 0px;
}
#SettingsPage QCheckBox#ToggleSwitch:focus {
    outline: none;
}
/* The toggle draws its own theme-aware cursor contour in paintEvent.
   Keep the stylesheet border neutral so QSS never fights the custom painter. */
#SettingsPage QCheckBox#ToggleSwitch[gamepadSelected="true"] {
    border: none;
    outline: none;
}
#SettingsPage QSlider::groove:horizontal {
    height: 5px;
    border-radius: 2px;
}
#SettingsPage QSlider::handle:horizontal {
    width: 13px;
    margin: -5px 0;
    border-radius: 6px;
}
#SettingsPage QScrollArea,
#SettingsPage QScrollArea QWidget,
#SettingsPage QScrollArea QWidget#qt_scrollarea_viewport {
    background: transparent;
    border: none;
}

/* Final V1.6 tab-pane cleanup: no border behind the rounded tab row. */
#SettingsTabs::pane { background: transparent; border: none; }

/* TEAL */

/* Common dark settings surface. The accent/selected state is supplied per theme below. */
#SettingsPage QGroupBox, #SettingsTabs::pane {
    color: #E5E7EB;
}
#SettingsTabs QTabBar::tab {
    background: rgba(2, 70, 73, 220);
    color: #FFFFFF;
    border: 1px solid rgba(0,242,254,55);
}
#SettingsTabs QTabBar::tab:selected {
    background: rgba(1, 72, 75, 245);
    border: 2px solid #00F2FE;
    color: #FFFFFF;
}
#SettingsPage QGroupBox {
    border: 1px solid rgba(0,242,254,90);
}
#SettingsPage QComboBox, #SettingsPage QLineEdit {
    background: rgba(17,24,39,220);
    color: #FFFFFF;
    border: 1px solid rgba(0,242,254,75);
}
#SettingsPage QComboBox QAbstractItemView {
    background: #111827;
    color: #FFFFFF;
    selection-background-color: #02676A;
    selection-color: #FFFFFF;
}
#SettingsPage QCheckBox { color: #E5E7EB; }
#SettingsPage QCheckBox::indicator {
    width: 13px; height: 13px;
    border: 1px solid #7C8A96;
    border-radius: 2px;
    background: #111827;
}
#SettingsPage QCheckBox::indicator:checked {
    background: #00A9AD;
    border: 1px solid #00F2FE;
}
#SettingsPage QSlider::groove:horizontal { background: #263445; }
#SettingsPage QSlider::handle:horizontal { background: #00F2FE; }
#SettingsPage QPushButton {
    background: rgba(2,70,73,225);
    color: #FFFFFF;
    border: 1px solid rgba(0,242,254,70);
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 28px;
}
#SettingsPage QPushButton:hover {
    background: rgba(1,91,94,240);
    border: 1px solid #00F2FE;
}

/* Graphite */
QWidget[bbTheme="GRAPHITE"] #SettingsTabs QTabBar::tab,
QWidget[bbTheme="GRAPHITE"] #SettingsPage QPushButton {
    background: rgba(58,58,60,225);
    color: #F2F2F7;
    border: 1px solid rgba(255,255,255,45);
}
QWidget[bbTheme="GRAPHITE"] #SettingsTabs QTabBar::tab:selected {
    background: rgba(35,75,112,245);
    border: 2px solid #0A84FF;
}
QWidget[bbTheme="GRAPHITE"] #SettingsPage QGroupBox { border: 1px solid rgba(10,132,255,90); }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QComboBox,
QWidget[bbTheme="GRAPHITE"] #SettingsPage QLineEdit {
    background: rgba(28,28,30,225); color: #F2F2F7; border: 1px solid rgba(10,132,255,80);
}
QWidget[bbTheme="GRAPHITE"] #SettingsPage QComboBox QAbstractItemView { background: #1C1C1E; color: #F2F2F7; selection-background-color: #0066CC; }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QCheckBox { color: #F2F2F7; }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QCheckBox::indicator:checked { background: #0A84FF; border: 1px solid #62A8FF; }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QSlider::groove:horizontal { background: #48484A; }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QSlider::handle:horizontal { background: #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QPushButton:hover { background: rgba(55,55,58,242); border: 1px solid #0A84FF; }

/* Steel Aqua */
QWidget[bbTheme="STEEL_AQUA"] #SettingsTabs QTabBar::tab,
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QPushButton {
    background: rgba(26,36,51,225);
    color: #E1EBF5;
    border: 1px solid rgba(86,196,220,70);
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsTabs QTabBar::tab:selected {
    background: rgba(48,66,88,245);
    border: 2px solid #56C4DC;
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QGroupBox { border: 1px solid rgba(86,196,220,100); }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QComboBox,
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QLineEdit {
    background: rgba(26,36,51,225); color: #E1EBF5; border: 1px solid rgba(86,196,220,85);
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QComboBox QAbstractItemView { background: #1A2433; color: #E1EBF5; selection-background-color: #304258; }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QCheckBox { color: #E1EBF5; }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QCheckBox::indicator:checked { background: #56C4DC; border: 1px solid #9BE7F5; }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QSlider::groove:horizontal { background: #34465B; }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QSlider::handle:horizontal { background: #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QPushButton:hover { background: rgba(48,66,88,242); border: 1px solid #56C4DC; }

/* Playback BBSelect keeps its normal surface. Compact audio actions share the
   standard Save/Reset palette and keep a thin, steady border in every state. */
QWidget[bbTheme="TEAL"] #AudioSettingsPage QComboBox#AudioOutputDeviceCombo { border-color: rgba(0, 242, 254, 75); }
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QComboBox#AudioOutputDeviceCombo { border-color: rgba(10, 132, 255, 80); }
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QComboBox#AudioOutputDeviceCombo { border-color: rgba(86, 196, 220, 85); }
#AudioSettingsPage QPushButton#AudioOutputRefreshButton,
#VideoSettingsPage QPushButton#VideoOutputRefreshButton {
    min-height: 18px;
    max-height: 18px;
    padding: 0 7px;
    border-radius: 5px;
    font-family: "Segoe UI";
    font-size: 12px;
    font-weight: 700;
    color: #FFFFFF;
    outline: none;
}
QWidget[bbTheme="TEAL"] #AudioSettingsPage QPushButton#AudioOutputRefreshButton,
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#VideoOutputRefreshButton,
QWidget[bbTheme="TEAL"] #AudioSettingsPage QPushButton#AudioTestButton {
    background: rgba(2, 103, 106, 220);
    border: 1px solid rgba(0, 242, 254, 70);
}
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QPushButton#AudioOutputRefreshButton,
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#VideoOutputRefreshButton,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QPushButton#AudioTestButton {
    background: rgba(58, 58, 60, 225);
    border: 1px solid rgba(255, 255, 255, 35);
}
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QPushButton#AudioOutputRefreshButton,
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#VideoOutputRefreshButton,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QPushButton#AudioTestButton {
    background: rgba(24, 34, 48, 235);
    border: 1px solid rgba(86, 196, 220, 80);
}

"""

# ===== Keyboard controls: professional keycaps / remap controls =====
# These rules only affect the settings panel. Video rendering and game screen are untouched.
SETTINGS_QSS += r"""
#ControlsContent { background: transparent; }
#ControllerGroup { margin-top: 4px; }
#ControllerGroup::title { font-size: 17px; font-weight: bold; padding-left: 2px; }
#ControllerGroup QLabel#ControlHeader {
    color: #AAB7C4;
    font-size: 11px;
    font-weight: bold;
    text-transform: uppercase;
    letter-spacing: 1px;
    padding: 2px 0 5px 0;
}
#ControllerGroup QLabel#ControlAction {
    background: transparent;
    color: #E8EEF5;
    font-size: 11px;
    font-weight: bold;
    padding-left: 3px;
}
#ControllerGroup QLineEdit#KeyCap {
    min-height: 24px;
    max-height: 24px;
    padding: 0 6px;
    border-radius: 5px;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 0px;
}
#ControllerGroup QPushButton#RemapButton {
    min-width: 104px;
    max-width: 104px;
    min-height: 24px;
    max-height: 24px;
    padding: 0 4px;
    border-radius: 5px;
    font-size: 11px;
    font-weight: bold;
}
#ControllerGroup QPushButton#RemapButton[capturing="true"] {
    font-size: 11px;
}
"""

SETTINGS_QSS += r"""
/* Teal keycaps */
QWidget[bbTheme="TEAL"] #ControllerGroup QLabel#ControlHeader { color: #8FEFF1; }
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#KeyCap {
    background: rgba(8, 20, 31, 235);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 120);
}
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#KeyCap:focus,
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#KeyCap[capturing="true"] {
    border: 2px solid #00F2FE;
    background: rgba(1, 54, 56, 245);
}
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton {
    background: rgba(2, 103, 106, 225);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 90);
}
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton:hover { background: rgba(1, 91, 94, 242); border: 1px solid #00F2FE; }
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton[capturing="true"] { background: #00AEB3; border: 2px solid #00F2FE; color: #071417; }
"""

SETTINGS_QSS += r"""
/* Graphite keycaps */
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLabel#ControlHeader { color: #A9CFFF; }
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#KeyCap {
    background: rgba(20, 20, 22, 245);
    color: #F2F2F7;
    border: 1px solid rgba(10, 132, 255, 110);
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#KeyCap:focus,
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#KeyCap[capturing="true"] {
    border: 2px solid #0A84FF;
    background: rgba(35, 75, 112, 245);
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton {
    background: rgba(58, 58, 60, 235);
    color: #F2F2F7;
    border: 1px solid rgba(10, 132, 255, 90);
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton:hover { background: rgba(55, 55, 58, 245); border: 1px solid #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton[capturing="true"] { background: #0A84FF; border: 2px solid #63B3FF; color: #FFFFFF; }
"""

SETTINGS_QSS += r"""
/* Steel Aqua keycaps */
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLabel#ControlHeader { color: #8FD8E8; }
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#KeyCap {
    background: rgba(10, 18, 28, 245);
    color: #EAF4FC;
    border: 1px solid rgba(86, 196, 220, 115);
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#KeyCap:focus,
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#KeyCap[capturing="true"] {
    border: 2px solid #56C4DC;
    background: rgba(39, 77, 96, 245);
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton {
    background: rgba(42, 58, 78, 245);
    color: #E1EBF5;
    border: 1px solid rgba(86, 196, 220, 100);
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton:hover { background: rgba(48, 66, 88, 245); border: 1px solid #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton[capturing="true"] { background: #56C4DC; border: 2px solid #9BE7F5; color: #0E1722; }
"""

# ===== MEDIA SETTINGS POLISH =====
# Large, bold, white field labels for Video/Audio. Does not affect renderer or controls keycaps.
# The values stay theme-compatible; only the requested field names are forced to high-contrast white.
# Object names are used to keep the change isolated.
#
# Remove the native dotted focus rectangle from combo-box popup items.
# This is purely a Qt widget style change and does not touch video rendering.
SETTINGS_QSS += r"""
#VideoSettingsPage QLabel#SettingFieldLabel,
#AudioSettingsPage QLabel#SettingFieldLabel {
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 600;
    background: transparent;
    padding: 0;
}

#VideoSettingsPage QComboBox,
#AudioSettingsPage QComboBox {
    font-size: 13px;
    font-weight: bold;
}

#VideoSettingsPage QComboBox QAbstractItemView,
#AudioSettingsPage QComboBox QAbstractItemView {
    outline: none;
    border: 1px solid rgba(0,242,254,75);
}
#VideoSettingsPage QComboBox QAbstractItemView::item,
#AudioSettingsPage QComboBox QAbstractItemView::item {
    outline: none;
    border: none;
}
#VideoSettingsPage QComboBox QAbstractItemView::item:focus,
#AudioSettingsPage QComboBox QAbstractItemView::item:focus {
    outline: none;
    border: none;
}

#SettingsPage QPushButton#SaveSettingsButton,
#SettingsPage QPushButton#ResetSettingsButton,
#SettingsPage QPushButton#ReturnToGameButton {
    min-height: 30px;
    padding: 5px 12px;
    border-radius: 6px;
    font-size: 12px;
    font-weight: bold;
    color: #FFFFFF;
}

QWidget[bbTheme="TEAL"] #SettingsPage QPushButton#SaveSettingsButton {
    background: #02676A;
    color: #FFFFFF;
    border: 1px solid #00F2FE;
}
QWidget[bbTheme="TEAL"] #SettingsPage QPushButton#SaveSettingsButton:hover {
    background: #014E50;
}
QWidget[bbTheme="TEAL"] #SettingsPage QPushButton#ResetSettingsButton {
    background: #263445;
    color: #FFFFFF;
    border: 1px solid #7DE7EA;
}
QWidget[bbTheme="TEAL"] #SettingsPage QPushButton#ResetSettingsButton:hover {
    background: #34465B;
}

QWidget[bbTheme="GRAPHITE"] #SettingsPage QPushButton#SaveSettingsButton {
    background: #0066CC;
    color: #FFFFFF;
    border: 1px solid #0A84FF;
}
QWidget[bbTheme="GRAPHITE"] #SettingsPage QPushButton#SaveSettingsButton:hover {
    background: #0055AA;
}
QWidget[bbTheme="GRAPHITE"] #SettingsPage QPushButton#ResetSettingsButton {
    background: #48484A;
    color: #FFFFFF;
    border: 1px solid #8E8E93;
}
QWidget[bbTheme="GRAPHITE"] #SettingsPage QPushButton#ResetSettingsButton:hover {
    background: #5A5A5C;
}

QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QPushButton#SaveSettingsButton {
    background: #274D60;
    color: #FFFFFF;
    border: 1px solid #56C4DC;
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QPushButton#SaveSettingsButton:hover {
    background: #304258;
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QPushButton#ResetSettingsButton {
    background: #34465B;
    color: #FFFFFF;
    border: 1px solid #8FB8C4;
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QPushButton#ResetSettingsButton:hover {
    background: #40556C;
}
"""



# ===== STICK SETTINGS =====
# Compact dimensions stay identical to the audio sliders. The only visual
# enhancement is a theme-aware active track + outlined handle, limited to
# these two stick controls so the rest of the settings UI remains untouched.
SETTINGS_QSS += r"""
#StickSettingsGroup QSlider#StickDeadzoneSlider,
#StickSettingsGroup QSlider#StickSensitivitySlider {
    min-height: 12px;
    max-height: 12px;
    background: transparent;
}
#StickSettingsGroup QSlider#StickDeadzoneSlider::groove:horizontal,
#StickSettingsGroup QSlider#StickSensitivitySlider::groove:horizontal {
    height: 4px;
    border: 1px solid rgba(255,255,255,45);
    border-radius: 2px;
}
#StickSettingsGroup QSlider#StickDeadzoneSlider::handle:horizontal,
#StickSettingsGroup QSlider#StickSensitivitySlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}
#StickSettingsGroup QLabel#StickSettingValue {
    min-width: 92px;
    font-weight: bold;
    background: transparent;
}
#StickSettingsGroup QLabel#StickSettingInfo {
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 600;
    background: transparent;
    padding: 2px 0 0 0;
}
QWidget[bbTheme="TEAL"] #StickSettingsGroup QLabel#StickSettingValue { color: #00F2FE; }

/* Teal — active portion uses the existing theme accent. */
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider#StickDeadzoneSlider::groove:horizontal,
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider#StickSensitivitySlider::groove:horizontal {
    background: rgba(38,52,69,190);
    border-color: rgba(0,242,254,85);
}
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider#StickDeadzoneSlider::sub-page:horizontal,
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider#StickSensitivitySlider::sub-page:horizontal {
    background: #00F2FE;
    border-radius: 2px;
}
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider#StickDeadzoneSlider::handle:horizontal,
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider#StickSensitivitySlider::handle:horizontal {
    background: #00F2FE;
}

/* Graphite — active portion follows the same blue accent as the theme. */
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider#StickDeadzoneSlider::groove:horizontal,
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider#StickSensitivitySlider::groove:horizontal {
    background: #48484A;
    border-color: rgba(10,132,255,85);
}
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider#StickDeadzoneSlider::sub-page:horizontal,
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider#StickSensitivitySlider::sub-page:horizontal {
    background: #0A84FF;
    border-radius: 2px;
}
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider#StickDeadzoneSlider::handle:horizontal,
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider#StickSensitivitySlider::handle:horizontal {
    background: #0A84FF;
}

/* Steel Aqua — active portion follows the aqua theme accent. */
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider#StickDeadzoneSlider::groove:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider#StickSensitivitySlider::groove:horizontal {
    background: #34465B;
    border-color: rgba(86,196,220,90);
}
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider#StickDeadzoneSlider::sub-page:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider#StickSensitivitySlider::sub-page:horizontal {
    background: #56C4DC;
    border-radius: 2px;
}
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider#StickDeadzoneSlider::handle:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider#StickSensitivitySlider::handle:horizontal {
    background: #56C4DC;
}
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QLabel#StickSettingValue { color: #0A84FF; }
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QLabel#StickSettingValue { color: #56C4DC; }
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QLabel#StickSettingInfo { color: #F2F2F7; }
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QLabel#StickSettingInfo { color: #E1EBF5; }
"""

SETTINGS_QSS += r"""
#StickSettingsGroup {
    font-size: 17px;
    font-weight: bold;
}
#StickSettingsGroup::title {
    font-size: 17px;
    font-weight: bold;
}
#StickSettingsGroup QLabel#SettingFieldLabel {
    font-size: 13px;
    font-weight: 600;
}
"""

# ===== RUMBLE CONTROL — MATCH THE EXISTING STICK SLIDERS =====
# Reuse the established 12px rail/handle geometry and theme accents without
# changing the appearance of any existing controls.
SETTINGS_QSS += r"""
#RumbleSettingsGroup {
    font-size: 17px;
    font-weight: bold;
}
#RumbleSettingsGroup::title {
    font-size: 17px;
    font-weight: bold;
}
#RumbleSettingsGroup QLabel#SettingFieldLabel {
    font-size: 13px;
    font-weight: 600;
}
#RumbleSettingsGroup QSlider#RumbleDelaySlider {
    min-height: 12px;
    max-height: 12px;
    background: transparent;
}
#RumbleSettingsGroup QSlider#RumbleDelaySlider::groove:horizontal {
    height: 4px;
    background: rgba(38,52,69,190);
    border: 1px solid rgba(255,255,255,45);
    border-radius: 2px;
}
#RumbleSettingsGroup QSlider#RumbleDelaySlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}
#RumbleSettingsGroup QLabel#StickSettingValue {
    min-width: 92px;
    font-weight: bold;
    background: transparent;
}
#RumbleSettingsGroup QLabel#StickSettingInfo {
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 600;
    background: transparent;
    padding: 2px 0 0 0;
}
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QLabel#StickSettingValue { color: #00F2FE; }
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::groove:horizontal { background: rgba(38,52,69,190); border-color: rgba(0,242,254,85); }
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::sub-page:horizontal { background: #00F2FE; border-radius: 2px; }
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::handle:horizontal { background: #00F2FE; }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QLabel#StickSettingValue { color: #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QLabel#StickSettingInfo { color: #F2F2F7; }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::groove:horizontal { background: #48484A; border-color: rgba(10,132,255,85); }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::sub-page:horizontal { background: #0A84FF; border-radius: 2px; }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::handle:horizontal { background: #0A84FF; }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QLabel#StickSettingValue { color: #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QLabel#StickSettingInfo { color: #E1EBF5; }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::groove:horizontal { background: #34465B; border-color: rgba(86,196,220,90); }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::sub-page:horizontal { background: #56C4DC; border-radius: 2px; }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDelaySlider::handle:horizontal { background: #56C4DC; }
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDelaySlider[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDelaySlider[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDelaySlider[gamepadSelected="true"] {
    border: 1px solid rgba(255,255,255,220);
}
"""

# ===== SAVE/RESET BUTTONS — THEME-MATCHED HIGH-CONTRAST STYLE =====
# These buttons live beside the tabs, not inside #SettingsPage, so the
# selectors intentionally scope from the top-level bbTheme property.
SETTINGS_QSS += r"""
QPushButton#SaveSettingsButton,
QPushButton#ResetSettingsButton,
QPushButton#ReturnToGameButton,
QPushButton#SaveSettingsButton:disabled,
QPushButton#ResetSettingsButton:disabled,
QPushButton#ReturnToGameButton:disabled {
    min-height: 21px;
    padding: 3px 10px;
    border-radius: 6px;
    font-size: 10px;
    font-weight: bold;
    color: #FFFFFF;
    background-color: #26313F;
    border: 1px solid #6FBCC0;
}

/* Бирюзовая */
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton,
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton:disabled,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton:disabled {
    background-color: #075B5E;
    color: #FFFFFF;
    border: 2px solid #00F2FE;
}
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton:hover,
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton:pressed,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton:hover,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton:pressed {
    background-color: #06494C;
    color: #FFFFFF;
}
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton,
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton:disabled {
    background-color: #26313F;
    color: #FFFFFF;
    border: 2px solid #2F8F93;
}
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton:hover,
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton:pressed {
    background-color: #344153;
    color: #FFFFFF;
}

/* Graphite */
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton,
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton:disabled,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton:disabled {
    background-color: #174E82;
    color: #FFFFFF;
    border: 2px solid #0A84FF;
}
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton:hover,
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton:pressed,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton:hover,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton:pressed {
    background-color: #123F6A;
    color: #FFFFFF;
}
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton,
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton:disabled {
    background-color: #3B3B40;
    color: #FFFFFF;
    border: 2px solid #707075;
}
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton:hover,
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton:pressed {
    background-color: #505055;
    color: #FFFFFF;
}

/* Steel Aqua */
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton:disabled,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton:disabled {
    background-color: #244A5A;
    color: #FFFFFF;
    border: 2px solid #56C4DC;
}
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton:hover,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton:pressed,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton:hover,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton:pressed {
    background-color: #1D3D4B;
    color: #FFFFFF;
}
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton:disabled {
    background-color: #303D4D;
    color: #FFFFFF;
    border: 2px solid #70879A;
}
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton:hover,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton:pressed {
    background-color: #3B4B5E;
    color: #FFFFFF;
}
"""


# Audio page scrollbar: slim, rounded, and theme-aware to match Video.
SETTINGS_QSS += r"""
#AudioSettingsPage #AudioSettingsScroll { background: transparent; border: none; }
#AudioSettingsPage #AudioSettingsContent { background: transparent; }
#AudioSettingsPage #AudioSettingsScroll QScrollBar:vertical {
    width: 7px; min-width: 7px; max-width: 7px;
    background: transparent; margin: 2px 4px 2px 0px; border: none; border-radius: 3px;
}
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical {
    min-height: 44px; background: #075B5E; border: none; border-radius: 3px; margin: 0px;
}
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover { background: #00C8D3; }
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed { background: #00A8B0; }
#AudioSettingsPage #AudioSettingsScroll QScrollBar::add-line:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::sub-line:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::add-page:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::sub-page:vertical {
    background: transparent; border: none; height: 0px; width: 0px;
}
#AudioSettingsPage #AudioSettingsScroll QScrollBar:focus { outline: none; }
QWidget[bbTheme="TEAL"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical { background: #075B5E; border: none; }
QWidget[bbTheme="TEAL"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover { background: #00F2FE; }
QWidget[bbTheme="TEAL"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed { background: #00A8B0; }
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical { background: #3B3B40; border: none; }
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover { background: #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed { background: #0066CC; }
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical { background: #244A5A; border: none; }
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover { background: #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed { background: #3E9CB4; }
"""

# ===== SETTINGS SCROLLBAR — SLIM, ROUNDED, THEME-AWARE =====
# Real page scroll areas and BBSelect popups use the same slim 7px geometry.
# BBSelect keeps its own popup implementation so theme colors and in-window Z-order
# remain isolated from the page scroll areas.
SETTINGS_QSS += r"""
#SettingsPage QScrollArea QScrollBar:vertical {
    background: transparent;
    width: 7px;
    min-width: 7px;
    max-width: 7px;
    margin: 2px 4px 2px 0px;
    border: none;
    border-radius: 3px;
    outline: none;
}
#SettingsPage QScrollArea QScrollBar::handle:vertical {
    min-height: 44px;
    background: #075B5E;
    border: none;
    border-radius: 3px;
    margin: 0px;
}
#SettingsPage QScrollArea QScrollBar::handle:vertical:hover { background: #00C8D3; }
#SettingsPage QScrollArea QScrollBar::handle:vertical:pressed { background: #00A8B0; }
#SettingsPage QScrollArea QScrollBar::add-line:vertical,
#SettingsPage QScrollArea QScrollBar::sub-line:vertical,
#SettingsPage QScrollArea QScrollBar::add-page:vertical,
#SettingsPage QScrollArea QScrollBar::sub-page:vertical {
    background: transparent;
    border: none;
    height: 0px;
    width: 0px;
}
#SettingsPage QScrollArea QScrollBar:focus,
#SettingsPage QScrollArea QScrollBar::handle:vertical:focus { outline: none; }

QWidget[bbTheme="TEAL"] #SettingsPage QScrollArea QScrollBar::handle:vertical {
    background: #075B5E;
    border: none;
}
QWidget[bbTheme="TEAL"] #SettingsPage QScrollArea QScrollBar::handle:vertical:hover { background: #00F2FE; }
QWidget[bbTheme="TEAL"] #SettingsPage QScrollArea QScrollBar::handle:vertical:pressed { background: #00A8B0; }

QWidget[bbTheme="GRAPHITE"] #SettingsPage QScrollArea QScrollBar::handle:vertical {
    background: #3B3B40;
    border: none;
}
QWidget[bbTheme="GRAPHITE"] #SettingsPage QScrollArea QScrollBar::handle:vertical:hover { background: #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #SettingsPage QScrollArea QScrollBar::handle:vertical:pressed { background: #0066CC; }

QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QScrollArea QScrollBar::handle:vertical {
    background: #244A5A;
    border: none;
}
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QScrollArea QScrollBar::handle:vertical:hover { background: #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QScrollArea QScrollBar::handle:vertical:pressed { background: #3E9CB4; }
"""

# Gamepad caps use the same visual language as keyboard keycaps.
SETTINGS_QSS += r"""
#ControllerGroup QLineEdit#ControllerCap {
    min-height: 24px;
    max-height: 24px;
    padding: 0 6px;
    border-radius: 5px;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 0px;
}
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#ControllerCap {
    background: rgba(8, 20, 31, 235); color: #FFFFFF; border: 1px solid rgba(0, 242, 254, 120);
}
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#ControllerCap[capturing="true"] {
    border: 2px solid #00F2FE; background: rgba(1, 54, 56, 245);
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#ControllerCap {
    background: rgba(20, 20, 22, 245); color: #F2F2F7; border: 1px solid rgba(10, 132, 255, 110);
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#ControllerCap[capturing="true"] {
    border: 2px solid #0A84FF; background: rgba(35, 75, 112, 245);
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#ControllerCap {
    background: rgba(10, 18, 28, 245); color: #EAF4FC; border: 1px solid rgba(86, 196, 220, 115);
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#ControllerCap[capturing="true"] {
    border: 2px solid #56C4DC; background: rgba(39, 77, 96, 245);
}
"""

SETTINGS_QSS += r"""

/* ===== System settings / overlays ===== */
#SystemsSettingsPage QGroupBox {
    font-size: 17px;
    font-weight: bold;
}
#SystemsSettingsPage QLabel#SettingFieldLabel {
    font-size: 13px;
    font-weight: 600;
    color: #FFFFFF;
    background: transparent;
    padding: 0;
}
#SystemsSettingsPage QLabel#EngineInfoLabel {
    /* Keep checkpoint geometry; only notification text is compact. */
    font-size: 11px;
    font-weight: normal;
    min-height: 28px;
    padding: 5px 9px;
    border-radius: 5px;
    background: rgba(10, 35, 42, 140);
}
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QLabel#EngineInfoLabel { color: #FFFFFF; border: 1px solid rgba(0, 242, 254, 70); }
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QLabel#EngineInfoLabel { color: #FFFFFF; border: 1px solid rgba(10, 132, 255, 75); background: rgba(35, 35, 38, 180); }
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QLabel#EngineInfoLabel { color: #FFFFFF; border: 1px solid rgba(86, 196, 220, 80); background: rgba(28, 42, 57, 180); }
#SystemsSettingsPage QComboBox {
    font-size: 14px;
    font-weight: bold;
    min-height: 18px;
}
#SystemsSettingsPage QCheckBox {
    font-size: 13px;
    font-weight: bold;
    min-height: 30px;
    color: #FFFFFF;
}
#SystemsSettingsPage QComboBox QAbstractItemView,
#SystemsSettingsPage QComboBox QAbstractItemView::item,
#SystemsSettingsPage QComboBox QAbstractItemView::item:focus {
    outline: none;
    border: none;
}
#SettingsPage QComboBox:focus,
#SettingsPage QLineEdit:focus,
#SettingsPage QCheckBox:focus,
#SettingsTabs QTabBar::tab:focus {
    outline: none;
}
/* BIOS controls: compact action row, same surfaces/accent logic as the three core themes. */
#SystemsSettingsPage QLineEdit#BiosPathEdit {
    min-height: 21px;
    max-height: 21px;
    padding: 0px 8px;
    border-radius: 5px;
    font-size: 12px;
    font-weight: 600;
}
#SystemsSettingsPage QLabel#BiosStatusLabel {
    /* Keep checkpoint spacing; only notification text is compact. */
    min-height: 18px;
    padding: 0 2px;
    font-size: 11px;
    font-weight: normal;
}
#SystemsSettingsPage QPushButton#BiosFolderButton,
#SystemsSettingsPage QPushButton#BiosResetButton {
    min-height: 21px;
    max-height: 21px;
    padding: 0px 7px;
    border-radius: 5px;
    font-size: 12px;
    font-weight: 700;
    outline: none;
}
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QLineEdit#BiosPathEdit {
    background: rgba(10, 35, 42, 230);
    color: #EAFBFF;
    border: 1px solid rgba(0, 242, 254, 90);
}
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QLineEdit#BiosPathEdit {
    background: rgba(35, 35, 38, 235);
    color: #F2F2F7;
    border: 1px solid rgba(10, 132, 255, 95);
}
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QLineEdit#BiosPathEdit {
    background: rgba(28, 42, 57, 235);
    color: #F3F7FB;
    border: 1px solid rgba(86, 196, 220, 100);
}
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QPushButton#BiosFolderButton,
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QPushButton#BiosResetButton {
    background: rgba(2, 103, 106, 220);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 70);
}
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QPushButton#BiosFolderButton:hover,
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QPushButton#BiosResetButton:hover,
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QPushButton#BiosFolderButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QPushButton#BiosResetButton[gamepadSelected="true"] {
    background: rgba(1, 78, 80, 245);
    border: 2px solid #00F2FE;
}
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QPushButton#BiosFolderButton,
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QPushButton#BiosResetButton {
    background: rgba(58, 58, 60, 225);
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 35);
}
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QPushButton#BiosFolderButton:hover,
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QPushButton#BiosResetButton:hover,
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QPushButton#BiosFolderButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QPushButton#BiosResetButton[gamepadSelected="true"] {
    background: rgba(0, 102, 204, 230);
    border: 2px solid #0A84FF;
}
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QPushButton#BiosFolderButton,
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QPushButton#BiosResetButton {
    background: rgba(24, 34, 48, 235);
    color: #FFFFFF;
    border: 1px solid rgba(86, 196, 220, 80);
}
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QPushButton#BiosFolderButton:hover,
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QPushButton#BiosResetButton:hover,
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QPushButton#BiosFolderButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QPushButton#BiosResetButton[gamepadSelected="true"] {
    background: rgba(39, 77, 96, 245);
    border: 2px solid #56C4DC;
}
QWidget[bbTheme="TEAL"] #SystemsSettingsPage QLabel#BiosStatusLabel { color: #FFFFFF; }
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage QLabel#BiosStatusLabel { color: #FFFFFF; }
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage QLabel#BiosStatusLabel { color: #FFFFFF; }


"""


SETTINGS_QSS += r"""
/* AUDIO UI POLISH — based on V10, visual-only */
#AudioSettingsPage QLabel#AudioVolumeValue {
    color: #FFFFFF;
    font-size: 14px;
    font-weight: bold;
    background: transparent;
    padding: 0;
}
#AudioSettingsPage QSlider {
    min-height: 12px;
    max-height: 12px;
    background: transparent;
    border: none;
    padding: 0;
}
#AudioSettingsPage QSlider:focus {
    border: none;
}
#AudioSettingsPage QSlider::groove:horizontal {
    height: 4px;
    border-radius: 2px;
    background: rgba(115, 130, 145, 170);
    border: none;
}
#AudioSettingsPage QSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    background: #00F2FE;
    border: none;
}
#AudioSettingsPage QPushButton#AudioTestButton {
    min-width: 100px;
    max-width: 100px;
    min-height: 18px;
    max-height: 18px;
    padding: 0 2px;
    color: #FFFFFF;
    font-size: 9px;
    font-weight: bold;
    border-radius: 5px;
    outline: none;
}
"""


SETTINGS_QSS += r"""
/* ===== COMPACT SETTINGS COMBOBOXES ===== */
/* Use an 18px minimum for closed BBSelect fields; visual-only, isolated to settings. */
#VideoSettingsPage QComboBox,
#AudioSettingsPage QComboBox,
#SystemsSettingsPage QComboBox {
    min-height: 18px;
    padding: 2px 5px;
}
#VideoSettingsPage QComboBox::drop-down,
#AudioSettingsPage QComboBox::drop-down,
#SystemsSettingsPage QComboBox::drop-down {
    width: 20px;
}
"""


SETTINGS_QSS += r"""
/* ===== Unified slider geometry across all three themes =====
   Teal is the geometry reference: keep colors untouched, normalize only
   groove/handle dimensions for Video/Settings sliders. */
QWidget[bbTheme="TEAL"] #SettingsPage QSlider::groove:horizontal,
QWidget[bbTheme="GRAPHITE"] #SettingsPage QSlider::groove:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QSlider::groove:horizontal {
    height: 5px;
    border-radius: 2px;
}
QWidget[bbTheme="TEAL"] #SettingsPage QSlider::handle:horizontal,
QWidget[bbTheme="GRAPHITE"] #SettingsPage QSlider::handle:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #SettingsPage QSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}

/* Audio sliders use the same Teal reference geometry; theme colors remain
   defined by their existing theme rules. */
QWidget[bbTheme="TEAL"] #AudioSettingsPage QSlider::groove:horizontal,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QSlider::groove:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QSlider::groove:horizontal {
    height: 4px;
    border-radius: 2px;
}
QWidget[bbTheme="TEAL"] #AudioSettingsPage QSlider::handle:horizontal,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QSlider::handle:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}

/* Remap buttons use the existing gamepadSelected cursor. Only the outline
   changes; the button's normal theme background remains untouched. */
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border: 2px solid #00F2FE;
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border: 2px solid #0A84FF;
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border: 2px solid #56C4DC;
}
"""

SETTINGS_QSS += r"""

/* ===== Final gamepad selection highlight =====
   Visual-only controller cursor. Placed last so it wins over regular button borders. */
QWidget[gamepadSelected="true"] {
    outline: none;
}

QPushButton[gamepadSelected="true"],
QComboBox[gamepadSelected="true"],
QSlider[gamepadSelected="true"],
QLineEdit[gamepadSelected="true"] {
    outline: none;
    border-width: 2px;
    border-style: solid;
}

QWidget[bbTheme="TEAL"] QPushButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QComboBox[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QSlider[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QLineEdit[gamepadSelected="true"] {
    border-color: #00F2FE;
}

QWidget[bbTheme="GRAPHITE"] QPushButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QComboBox[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QSlider[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QLineEdit[gamepadSelected="true"] {
    border-color: #0A84FF;
}

QWidget[bbTheme="STEEL_AQUA"] QPushButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QComboBox[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QSlider[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QLineEdit[gamepadSelected="true"] {
    border-color: #56C4DC;
}

/* Return-to-game button is explicitly included in the same cursor treatment. */
QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    border-width: 2px;
    border-style: solid;
}


/* Footer navigation stays in the same theme family as the top tabs. */
QPushButton#SaveSettingsButton,
QPushButton#ResetSettingsButton,
QPushButton#ReturnToGameButton {
    border-radius: 5px;
    font-weight: bold;
}

QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    border: 2px solid #00F2FE;
    background: rgba(2, 103, 106, 220);
}

QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    border: 2px solid #0A84FF;
    background: rgba(58, 58, 60, 225);
}

QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    border: 2px solid #56C4DC;
    background: rgba(24, 34, 48, 235);
}

"""

SETTINGS_QSS += r"""
/* GUI navigation test: unified footer palette */
#SaveSettingsButton, #ResetSettingsButton {
    background: #075F66;
    color: #FFFFFF;
    border: 1px solid #00F2FE;
    border-radius: 7px;
    font-weight: 700;
}
#SaveSettingsButton:hover, #ResetSettingsButton:hover {
    background: #0A737B;
    color: #FFFFFF;
}
#SaveSettingsButton:focus, #ResetSettingsButton:focus {
    background: #0A737B;
    color: #FFFFFF;
    border: 2px solid #00F2FE;
    outline: none;
}
"""


SETTINGS_QSS += r"""
/* FINAL FOOTER PALETTE MATCH: same family as top tabs */
QPushButton#SaveSettingsButton,
QPushButton#ResetSettingsButton,
QPushButton#ReturnToGameButton {
    color: #FFFFFF;
    font-weight: bold;
    border-radius: 5px;
    outline: none;
}

/* Teal: footer matches the normal top-tab palette; focused item uses the selected-tab palette. */
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton,
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton {
    background-color: rgba(2, 103, 106, 220);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 70);
}
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton:hover,
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton:hover,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton:hover,
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton:pressed,
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton:pressed,
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton:pressed,
QWidget[bbTheme="TEAL"] QPushButton#SaveSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QPushButton#ResetSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    background-color: rgba(1, 78, 80, 245);
    color: #FFFFFF;
    border: 2px solid #00F2FE;
}

/* Graphite */
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton,
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton {
    background-color: rgba(58, 58, 60, 225);
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 35);
}
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton:hover,
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton:hover,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton:hover,
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton:pressed,
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton:pressed,
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton:pressed,
QWidget[bbTheme="GRAPHITE"] QPushButton#SaveSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QPushButton#ResetSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    background-color: rgba(0, 102, 204, 230);
    color: #FFFFFF;
    border: 2px solid #0A84FF;
}

/* Aquamarine / Steel Aqua */
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton {
    background-color: rgba(24, 34, 48, 235);
    color: #FFFFFF;
    border: 1px solid rgba(86, 196, 220, 80);
}
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton:hover,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton:hover,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton:hover,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton:pressed,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton:pressed,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton:pressed,
QWidget[bbTheme="STEEL_AQUA"] QPushButton#SaveSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ResetSettingsButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    background-color: rgba(39, 77, 96, 245);
    color: #FFFFFF;
    border: 2px solid #56C4DC;
}
"""

SETTINGS_QSS += r"""
/* V1.6: clean border-first surfaces and stronger keyboard/mouse affordances. */
#SettingsPage QGroupBox { background: transparent; }
#SettingsPage QLabel#SettingsInfo { background: transparent; }
#SettingsPage QPushButton {
    min-height: 29px;
    border: 1px solid rgba(0, 242, 254, 55);
}
#SettingsPage QPushButton:hover {
    border-width: 2px;
}
#SettingsPage QComboBox:hover,
#SettingsPage QLineEdit:hover {
    border-width: 2px;
}
#SettingsPage QTabBar::tab {
    transition: none;
}
"""

SETTINGS_QSS += r"""
/* ===== V1.7 SHADER UI DESIGN: ported from legacy shader test ===== */
#VideoSettingsPage #VideoSettingsScroll { background: transparent; border: none; }
#VideoSettingsPage #VideoSettingsContent { background: transparent; }
#VideoSettingsPage #VideoSettingsScroll QScrollBar:vertical {
    width: 7px; min-width: 7px; max-width: 7px;
    background: transparent; margin: 2px 4px 2px 0px; border: none; border-radius: 3px;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical {
    min-height: 44px;
    border-radius: 3px;
    margin: 0px;
}

/* Video scrollbar follows the same active-theme accent family as Controls. */
QWidget[bbTheme="TEAL"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical {
    background: #075B5E; border: none;
}
QWidget[bbTheme="TEAL"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover {
    background: #00F2FE;
}
QWidget[bbTheme="TEAL"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed {
    background: #00A8B0;
}
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical {
    background: #3B3B40; border: none;
}
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover {
    background: #0A84FF;
}
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed {
    background: #0066CC;
}
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical {
    background: #244A5A; border: none;
}
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover {
    background: #56C4DC;
}
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed {
    background: #3E9CB4;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar::add-line:vertical,
#VideoSettingsPage #VideoSettingsScroll QScrollBar::sub-line:vertical,
#VideoSettingsPage #VideoSettingsScroll QScrollBar::add-page:vertical,
#VideoSettingsPage #VideoSettingsScroll QScrollBar::sub-page:vertical {
    background: transparent; border: none; height: 0px; width: 0px;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar:focus { outline: none; }
#VideoSettingsPage QGroupBox#ShaderGroupBox { color: #FFFFFF; }
#VideoSettingsPage QLabel#ShaderFieldLabel { color: #FFFFFF; background: transparent; font-size: 13px; font-weight: bold; }
#VideoSettingsPage QLabel#ShaderInfoLabel { color: #FFFFFF; background: transparent; font-size: 11px; font-weight: normal; }
#VideoSettingsPage QComboBox#ShaderComboBox { min-height: 18px; padding: 2px 5px; border-radius: 5px; font-size: 13px; font-weight: bold; }
#VideoSettingsPage QPushButton#ShaderFolderButton,
#VideoSettingsPage QPushButton#ShaderScanButton,
#VideoSettingsPage QPushButton#ShaderSettingsButton {
    min-height: 20px; padding: 2px 8px; border-radius: 5px; font-size: 11px; font-weight: bold;
}
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderFolderButton,
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderScanButton,
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderSettingsButton {
    background: rgba(2,103,106,220); color: #FFFFFF; border: 1px solid rgba(0,242,254,70);
}
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderFolderButton:hover,
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderScanButton:hover,
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderSettingsButton:hover { background: rgba(1,78,80,245); }
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderFolderButton,
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderScanButton,
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderSettingsButton {
    background: rgba(58,58,60,225); color: #FFFFFF; border: 1px solid rgba(255,255,255,35);
}
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderFolderButton:hover,
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderScanButton:hover,
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderSettingsButton:hover { background: rgba(0,102,204,230); }
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderFolderButton,
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderScanButton,
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderSettingsButton {
    background: rgba(24,34,48,235); color: #FFFFFF; border: 1px solid rgba(86,196,220,80);
}
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderFolderButton:hover,
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderScanButton:hover,
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderSettingsButton:hover { background: rgba(39,77,96,245); }
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderFolderButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderScanButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] #VideoSettingsPage QPushButton#ShaderSettingsButton[gamepadSelected="true"] {
    background: rgba(1,78,80,245); border: 2px solid #00F2FE;
}
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderFolderButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderScanButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QPushButton#ShaderSettingsButton[gamepadSelected="true"] {
    background: rgba(0,102,204,230); border: 2px solid #0A84FF;
}
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderFolderButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderScanButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QPushButton#ShaderSettingsButton[gamepadSelected="true"] {
    background: rgba(39,77,96,245); border: 2px solid #56C4DC;
}
QWidget[bbTheme="TEAL"] #VideoSettingsPage QLabel#ShaderInfoLabel,
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage QLabel#ShaderInfoLabel,
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage QLabel#ShaderInfoLabel {
    font-size: 11px;
    font-weight: normal;
}
"""

# ===== AUDIO SLIDER POLISH =====
# Match the stick-slider visual language without changing audio behavior.
# No extra frame around the track; only a clean track, theme-colored active
# portion, and the same 12px outlined handle used by stick settings.
SETTINGS_QSS += r"""
#AudioSettingsPage QSlider {
    min-height: 12px;
    max-height: 12px;
    background: transparent;
    border: none;
    padding: 0;
}
#AudioSettingsPage QSlider:focus {
    border: none;
}
#AudioSettingsPage QSlider::groove:horizontal {
    height: 4px;
    border: none;
    border-radius: 2px;
}
#AudioSettingsPage QSlider::sub-page:horizontal {
    border: none;
    border-radius: 2px;
}
#AudioSettingsPage QSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}

QWidget[bbTheme="TEAL"] #AudioSettingsPage QSlider::groove:horizontal {
    background: #263445;
}
QWidget[bbTheme="TEAL"] #AudioSettingsPage QSlider::sub-page:horizontal {
    background: #00F2FE;
}
QWidget[bbTheme="TEAL"] #AudioSettingsPage QSlider::handle:horizontal {
    background: #00F2FE;
}

QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QSlider::groove:horizontal {
    background: #48484A;
}
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QSlider::sub-page:horizontal {
    background: #0A84FF;
}
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QSlider::handle:horizontal {
    background: #0A84FF;
}

QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QSlider::groove:horizontal {
    background: #34465B;
}
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QSlider::sub-page:horizontal {
    background: #56C4DC;
}
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QSlider::handle:horizontal {
    background: #56C4DC;
}
"""

# ===== GAMEPAD SLIDER SELECTION MARKER =====
# Keep this block last: the final audio-slider polish above intentionally sets
# border:none, so the controller cursor must be restored after those base rules.
# This is visual-only: gamepadSelected is already maintained by the existing
# navigation code, and slider values/signals remain untouched.
SETTINGS_QSS += r"""
QWidget[bbTheme="TEAL"] #AudioSettingsPage QSlider[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] #StickSettingsGroup QSlider[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDurationSlider[gamepadSelected="true"] {
    border: 2px solid #00F2FE;
    border-radius: 6px;
    padding: 0px;
}

QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QSlider[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #StickSettingsGroup QSlider[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDurationSlider[gamepadSelected="true"] {
    border: 2px solid #0A84FF;
    border-radius: 6px;
    padding: 0px;
}

QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QSlider[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #StickSettingsGroup QSlider[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDurationSlider[gamepadSelected="true"] {
    border: 2px solid #56C4DC;
    border-radius: 6px;
    padding: 0px;
}
"""


# ===== SETTINGS TYPOGRAPHY / OVERFLOW NORMALIZATION =====
# One body font/size for all settings controls across all three themes.

# ===== Core applicability notices: compact text only =====
SETTINGS_QSS += r"""
#AudioSettingsPage QLabel#CoreOptionInfoLabel,
#VideoSettingsPage QLabel#CoreOptionInfoLabel,
#SystemsSettingsPage QLabel#CoreOptionInfoLabel {
    color: #FFFFFF;
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: normal;
    background: transparent;
    padding: 1px 2px;
    margin: 0;
}
"""


# ===== AUDIO SCROLL + SETTINGS TYPOGRAPHY / BBSelect CONSISTENCY =====
# Match settings-field labels on Controls/System to the established Video/Audio
# hierarchy. Keep purpose-specific small labels/notices governed by their more
# specific selectors (ControlHeader, ControlAction, StickSettingInfo, CoreOptionInfoLabel).
SETTINGS_QSS += r"""
#SettingsPage QLabel,
#SystemsSettingsPage QLabel {
    font-family: "Segoe UI";
    font-size: 15px;
    font-weight: bold;
}
#SettingsPage QGroupBox {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: bold;
}
#SettingsPage QGroupBox#ControllerGroup::title {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: bold;
}
#SettingsPage QLabel#SettingFieldLabel,
#SystemsSettingsPage QLabel#SettingFieldLabel,
#VideoSettingsPage QLabel#SettingFieldLabel,
#AudioSettingsPage QLabel#SettingFieldLabel {
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: bold;
    color: #FFFFFF;
    background: transparent;
}
#SettingsPage QLabel#StickSettingValue {
    font-family: "Segoe UI";
    font-size: 14px;
    font-weight: bold;
}

/* Closed BBSelect fields only. The in-window popup/list has a separate stylesheet
   in gui/settings_panel.py and is intentionally not altered by these selectors. */
#SettingsPage QComboBox,
#VideoSettingsPage QComboBox,
#AudioSettingsPage QComboBox,
#SystemsSettingsPage QComboBox {
    min-height: 18px;
    padding: 2px 5px;
}
#VideoSettingsPage QComboBox,
#AudioSettingsPage QComboBox {
    font-size: 11px;
}
#SystemsSettingsPage QComboBox {
    font-size: 12px;
}
#VideoSettingsPage QComboBox#ShaderComboBox {
    font-size: 11px;
    min-height: 18px;
    padding: 2px 5px;
}
"""


# ===== CONSISTENT SETTINGS / CONTROLS TYPOGRAPHY =====
# One font family with deliberate hierarchy: section titles 17px, setting names 13px,
# and compact control actions/keycaps/remap labels 11px in all three themes.
# This last layer supersedes older one-off sizes without changing control behavior.
SETTINGS_QSS += r"""
#SettingsPage QGroupBox,
#VideoSettingsPage QGroupBox,
#AudioSettingsPage QGroupBox,
#SystemsSettingsPage QGroupBox {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: 700;
}
#SettingsPage QGroupBox::title,
#VideoSettingsPage QGroupBox::title,
#AudioSettingsPage QGroupBox::title,
#SystemsSettingsPage QGroupBox::title {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: 700;
}
#SettingsPage QGroupBox#ControllerGroup::title {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: 700;
    padding-left: 2px;
}
#SettingsPage QLabel#SettingFieldLabel,
#VideoSettingsPage QLabel#SettingFieldLabel,
#AudioSettingsPage QLabel#SettingFieldLabel,
#SystemsSettingsPage QLabel#SettingFieldLabel {
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: 700;
}
#SettingsPage QLabel#ControlHeader,
#SettingsPage QLabel#ControlAction,
#SettingsPage QLineEdit#KeyCap,
#SettingsPage QLineEdit#ControllerCap,
#SettingsPage QPushButton#RemapButton {
    font-family: "Segoe UI";
    font-size: 11px;
}
#SettingsPage QLabel#ControlHeader {
    font-weight: 700;
    letter-spacing: 0px;
    padding: 1px 0 3px 0;
}
#SettingsPage QLabel#ControlAction {
    font-weight: 700;
    padding-left: 2px;
}
#SettingsPage QLineEdit#KeyCap,
#SettingsPage QLineEdit#ControllerCap {
    min-height: 24px;
    max-height: 24px;
    padding: 0 6px;
    border-radius: 5px;
    font-weight: 700;
    letter-spacing: 0px;
}
#SettingsPage QPushButton#RemapButton[capturing="true"] { font-family: "Segoe UI"; font-size: 11px; }
#SettingsPage QPushButton#RemapButton {
    min-width: 104px;
    max-width: 104px;
    min-height: 24px;
    max-height: 24px;
    padding: 0 4px;
    border-radius: 5px;
    font-weight: 700;
}
#SettingsPage QLabel#StickSettingValue {
    font-family: "Segoe UI";
    font-size: 12px;
    font-weight: 700;
}
#AudioSettingsPage QPushButton#AudioTestButton {
    min-width: 100px;
    max-width: 100px;
    min-height: 18px;
    max-height: 18px;
    padding: 0 2px;
    font-family: "Segoe UI";
    font-size: 9px;
    font-weight: 700;
    border-radius: 5px;
}
"""


# ===== V1.1.2: SETTINGS TEXT +10% WEIGHT =====
# Use Segoe UI Medium for regular settings content. Section names retain their
# existing bold hierarchy; remap actions and compact explanatory text stay regular.
SETTINGS_QSS += r"""
#SettingsPage QLabel,
#SystemsSettingsPage QLabel,
#VideoSettingsPage QLabel,
#AudioSettingsPage QLabel,
#SettingsPage QCheckBox,
#SettingsPage QComboBox,
#SettingsPage QLineEdit,
#SettingsPage QPushButton,
#SystemsSettingsPage QCheckBox,
#SystemsSettingsPage QComboBox,
#SystemsSettingsPage QLineEdit,
#SystemsSettingsPage QPushButton,
#VideoSettingsPage QCheckBox,
#VideoSettingsPage QComboBox,
#VideoSettingsPage QLineEdit,
#VideoSettingsPage QPushButton,
#AudioSettingsPage QCheckBox,
#AudioSettingsPage QComboBox,
#AudioSettingsPage QLineEdit,
#AudioSettingsPage QPushButton {
    font-weight: 500;
}
#SettingsPage QGroupBox,
#VideoSettingsPage QGroupBox,
#AudioSettingsPage QGroupBox,
#SystemsSettingsPage QGroupBox {
    font-weight: normal;
}
#SettingsPage QGroupBox::title,
#VideoSettingsPage QGroupBox::title,
#AudioSettingsPage QGroupBox::title,
#SystemsSettingsPage QGroupBox::title {
    font-weight: 700;
}
/* Keep the Remap/Переназначить action calm and never heavier than its keycap. */
#SettingsPage QPushButton#RemapButton,
#SettingsPage #ControllerGroup QPushButton#RemapButton,
#SettingsPage #ControllerGroup QPushButton#RemapButton[capturing="true"] {
    font-weight: normal;
}
/* Small information text is deliberately compact and never bold. */
#VideoSettingsPage QLabel#ShaderInfoLabel,
#VideoSettingsPage QLabel#CoreOptionInfoLabel,
#AudioSettingsPage QLabel#CoreOptionInfoLabel,
#SystemsSettingsPage QLabel#CoreOptionInfoLabel,
#SystemsSettingsPage QLabel#EngineInfoLabel,
#SystemsSettingsPage QLabel#BiosStatusLabel,
#SettingsPage QLabel#StickSettingInfo {
    font-weight: normal;
}
"""

# Settings body text uses Medium (500); section hierarchy remains bold.
SETTINGS_QSS += r"""
#SettingsPage QLabel#SettingFieldLabel,
#SystemsSettingsPage QLabel#SettingFieldLabel,
#VideoSettingsPage QLabel#SettingFieldLabel,
#AudioSettingsPage QLabel#SettingFieldLabel,
#SettingsPage QLabel#ControlAction {
    font-weight: 500;
}
"""

# ===== V1.1.2 release polish: controller remap cursor + body weight =====
# A crisp 2px ring on the gamepad-focused Remap action. Mouse hover uses
# the same accent and thickness; remap/capture behavior remains unchanged.
SETTINGS_QSS += r"""
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border-width: 2px;
}
"""


# ===== Requested unified typography scale (V1.1.2 follow-up) =====
# Presentation-only overrides: preserve all existing control geometry, layouts,
# theme colors, renderer and input/navigation behavior.
SETTINGS_QSS += r"""
/* Ordinary settings text and field values: Segoe UI Semibold (600), 13px. */
#SettingsPage,
#SettingsPage QLabel,
#SettingsPage QCheckBox,
#SettingsPage QComboBox,
#SettingsPage QLineEdit,
#SettingsPage QPushButton,
#VideoSettingsPage,
#VideoSettingsPage QLabel,
#VideoSettingsPage QCheckBox,
#VideoSettingsPage QComboBox,
#VideoSettingsPage QLineEdit,
#VideoSettingsPage QPushButton,
#AudioSettingsPage,
#AudioSettingsPage QLabel,
#AudioSettingsPage QCheckBox,
#AudioSettingsPage QComboBox,
#AudioSettingsPage QLineEdit,
#AudioSettingsPage QPushButton,
#SystemsSettingsPage,
#SystemsSettingsPage QLabel,
#SystemsSettingsPage QCheckBox,
#SystemsSettingsPage QComboBox,
#SystemsSettingsPage QLineEdit,
#SystemsSettingsPage QPushButton {
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: 600;
}

/* Action names in the controls list follow the main text: 13px / 600. */
#SettingsPage QLabel#ControlAction {
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: 600;
}

/* Setting names/labels: 13px Semibold (600). */
#SettingsPage QLabel#SettingFieldLabel,
#VideoSettingsPage QLabel#SettingFieldLabel,
#AudioSettingsPage QLabel#SettingFieldLabel,
#SystemsSettingsPage QLabel#SettingFieldLabel {
    font-family: "Segoe UI";
    font-size: 13px;
    font-weight: 600;
}

/* Section/group headings: 17px Semibold (600), 100 weight units lighter. */
#SettingsPage QGroupBox,
#VideoSettingsPage QGroupBox,
#AudioSettingsPage QGroupBox,
#SystemsSettingsPage QGroupBox {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: 600;
}
#SettingsPage QGroupBox::title,
#VideoSettingsPage QGroupBox::title,
#AudioSettingsPage QGroupBox::title,
#SystemsSettingsPage QGroupBox::title {
    font-family: "Segoe UI";
    font-size: 17px;
    font-weight: 600;
}

/* Compact informational/help text: 11px Regular (400). */
#VideoSettingsPage QLabel#ShaderInfoLabel,
#VideoSettingsPage QLabel#CoreOptionInfoLabel,
#AudioSettingsPage QLabel#CoreOptionInfoLabel,
#SystemsSettingsPage QLabel#CoreOptionInfoLabel,
#SystemsSettingsPage QLabel#EngineInfoLabel,
#SystemsSettingsPage QLabel#BiosStatusLabel,
#SettingsPage QLabel#StickSettingInfo,
#SettingsPage QLabel#SettingHint {
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: 400;
}

/* Remap actions stay compact and regular: 11px / 400. */
#SettingsPage QPushButton#RemapButton,
#SettingsPage #ControllerGroup QPushButton#RemapButton,
#SettingsPage #ControllerGroup QPushButton#RemapButton[capturing="true"] {
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: 400;
}

/* Same 2px theme-colored cursor for gamepad selection and mouse hover. */
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton:enabled:hover,
QWidget[bbTheme="TEAL"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border: 2px solid #00F2FE;
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton:enabled:hover,
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border: 2px solid #0A84FF;
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton:enabled:hover,
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QPushButton#RemapButton[gamepadSelected="true"] {
    border: 2px solid #56C4DC;
}
"""



# ===== V1.1.3 Nestopia style restoration =====
# The pages use their own objectNames (VideoSettingsPage / AudioSettingsPage /
# SystemsSettingsPage), so legacy #SettingsPage-only rules do not reach them.
# Keep their scroll content transparent and restore the common slim rounded,
# theme-aware scrollbar without changing the page layout or scroll behaviour.
SETTINGS_QSS += r"""
#VideoSettingsPage #VideoSettingsScroll,
#AudioSettingsPage #AudioSettingsScroll,
#SystemsSettingsPage #SystemsSettingsScroll {
    background: transparent;
    border: none;
}
#VideoSettingsPage #VideoSettingsContent,
#AudioSettingsPage #AudioSettingsContent,
#SystemsSettingsPage #SystemsSettingsContent {
    background: transparent;
    border: none;
}
#VideoSettingsPage #VideoSettingsScroll QWidget#qt_scrollarea_viewport,
#AudioSettingsPage #AudioSettingsScroll QWidget#qt_scrollarea_viewport,
#SystemsSettingsPage #SystemsSettingsScroll QWidget#qt_scrollarea_viewport {
    background: transparent;
    border: none;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar:vertical,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar:vertical {
    width: 7px;
    min-width: 7px;
    max-width: 7px;
    background: transparent;
    margin: 2px 4px 2px 0px;
    border: none;
    border-radius: 3px;
    outline: none;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical {
    min-height: 44px;
    background: #075B5E;
    border: none;
    border-radius: 3px;
    margin: 0px;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:hover { background: #00C8D3; }
#VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:pressed { background: #00A8B0; }
#VideoSettingsPage #VideoSettingsScroll QScrollBar::add-line:vertical,
#VideoSettingsPage #VideoSettingsScroll QScrollBar::sub-line:vertical,
#VideoSettingsPage #VideoSettingsScroll QScrollBar::add-page:vertical,
#VideoSettingsPage #VideoSettingsScroll QScrollBar::sub-page:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::add-line:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::sub-line:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::add-page:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::sub-page:vertical,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::add-line:vertical,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::sub-line:vertical,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::add-page:vertical,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar::sub-page:vertical {
    background: transparent;
    border: none;
    height: 0px;
    width: 0px;
}
#VideoSettingsPage #VideoSettingsScroll QScrollBar:focus,
#AudioSettingsPage #AudioSettingsScroll QScrollBar:focus,
#SystemsSettingsPage #SystemsSettingsScroll QScrollBar:focus { outline: none; }

QWidget[bbTheme="TEAL"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical,
QWidget[bbTheme="TEAL"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical,
QWidget[bbTheme="TEAL"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical { background: #075B5E; }
QWidget[bbTheme="TEAL"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover,
QWidget[bbTheme="TEAL"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover,
QWidget[bbTheme="TEAL"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:hover { background: #00F2FE; }
QWidget[bbTheme="TEAL"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed,
QWidget[bbTheme="TEAL"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed,
QWidget[bbTheme="TEAL"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:pressed { background: #00A8B0; }

QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical,
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical { background: #3B3B40; }
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover,
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:hover { background: #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed,
QWidget[bbTheme="GRAPHITE"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:pressed { background: #0066CC; }

QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical,
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical { background: #244A5A; }
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:hover,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:hover,
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:hover { background: #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoSettingsScroll QScrollBar::handle:vertical:pressed,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical:pressed,
QWidget[bbTheme="STEEL_AQUA"] #SystemsSettingsPage #SystemsSettingsScroll QScrollBar::handle:vertical:pressed { background: #3E9CB4; }


"""

# Unsupported keyboard actions use the same red status-marker language as the
# BIOS status indicator. The key stays visible, but the remap action is disabled.
SETTINGS_QSS += r"""
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#KeyCap[unsupported="true"],
QWidget[bbTheme="TEAL"] #ControllerGroup QLineEdit#ControllerCap[unsupported="true"] {
    color: #FF5757; background: rgba(76, 12, 18, 210); border: 1px solid rgba(255, 72, 84, 170);
    font-size: 14px; font-weight: 900;
}
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#KeyCap[unsupported="true"],
QWidget[bbTheme="GRAPHITE"] #ControllerGroup QLineEdit#ControllerCap[unsupported="true"] {
    color: #FF5757; background: rgba(76, 12, 18, 220); border: 1px solid rgba(255, 72, 84, 180);
    font-size: 14px; font-weight: 900;
}
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#KeyCap[unsupported="true"],
QWidget[bbTheme="STEEL_AQUA"] #ControllerGroup QLineEdit#ControllerCap[unsupported="true"] {
    color: #FF5757; background: rgba(76, 12, 18, 210); border: 1px solid rgba(255, 72, 84, 170);
    font-size: 14px; font-weight: 900;
}
"""



SETTINGS_QSS += r"""
#AudioSettingsPage QLabel#AdvancedSettingsCategory {
    color: #FFFFFF; background: transparent;
}
"""

# ===== Compact foldouts for advanced engine options =====
# Keep the two audio sections inline and transparent; use the existing theme
# accents only for hover/gamepad focus, not a filled card background.
SETTINGS_QSS += r"""
#AudioSettingsPage QPushButton#AdvancedSettingsDisclosure {
    background: transparent; color: #FFFFFF; border: 1px solid transparent;
    border-radius: 4px; padding: 1px 3px; text-align: left;
    font-family: "Segoe UI"; font-size: 12px; font-weight: 600; min-height: 18px;
}
QWidget[bbTheme="TEAL"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:hover,
QWidget[bbTheme="TEAL"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:focus,
QWidget[bbTheme="TEAL"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(2, 70, 73, 70); border: 2px solid #00F2FE;
}
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:hover,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:focus,
QWidget[bbTheme="GRAPHITE"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(58, 58, 60, 80); border: 2px solid #0A84FF;
}
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:hover,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:focus,
QWidget[bbTheme="STEEL_AQUA"] #AudioSettingsPage QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(48, 66, 88, 80); border: 2px solid #56C4DC;
}
#AudioSettingsPage QPushButton#AdvancedSettingsDisclosure:disabled {
    color: #77838E; background: transparent; border-color: transparent;
}

"""

# mGBA performance is a dedicated foldout inside the Audio page. Keep the
# established 2px focus treatment for Genesis/Nestopia, but give this mGBA
# control a flat, compact BlackBoxEmu disclosure treatment.




SETTINGS_QSS += r"""
/* ===== AUDIO CURSOR GEOMETRY: standard 7px bar, 2px focus outline ===== */
#AudioSettingsPage #AudioSettingsScroll QScrollBar:vertical {
    width: 7px;
    min-width: 7px;
    max-width: 7px;
    background: transparent;
    margin: 2px 4px 2px 0px;
    border: none;
    border-radius: 3px;
    outline: none;
}
#AudioSettingsPage #AudioSettingsScroll QScrollBar::handle:vertical {
    min-height: 44px;
    background: #075B5E;
    border: none;
    border-radius: 3px;
    margin: 0px;
}
#AudioSettingsPage #AudioSettingsScroll QScrollBar::add-line:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::sub-line:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::add-page:vertical,
#AudioSettingsPage #AudioSettingsScroll QScrollBar::sub-page:vertical {
    background: transparent;
    border: none;
    height: 0px;
    width: 0px;
}
"""


SETTINGS_QSS += r"""
/* V1.1.4: exact closed BBSelect height. The popup rows are a separate widget.
   Typography, weight, dropdown arrow width and existing padding stay unchanged. */
#SettingsPage QComboBox,
#VideoSettingsPage QComboBox,
#AudioSettingsPage QComboBox,
#SystemsSettingsPage QComboBox {
    height: 16px;
    min-height: 16px;
    max-height: 16px;
    padding: 2px 5px;
}
#VideoSettingsPage QComboBox#ShaderComboBox {
    height: 16px;
    min-height: 16px;
    max-height: 16px;
    padding: 2px 5px;
}
"""


SETTINGS_QSS += r"""
/* V1.1.4 haptics: apply the existing stick-slider proportions to all three
   rumble controls; each theme uses its own established accent color. */
#RumbleSettingsGroup QSlider#RumbleStrengthSlider,
#RumbleSettingsGroup QSlider#RumbleDurationSlider {
    min-height: 12px;
    max-height: 12px;
    background: transparent;
}
#RumbleSettingsGroup QSlider#RumbleStrengthSlider::groove:horizontal,
#RumbleSettingsGroup QSlider#RumbleDurationSlider::groove:horizontal {
    height: 4px;
    background: rgba(38,52,69,190);
    border: 1px solid rgba(255,255,255,45);
    border-radius: 2px;
}
#RumbleSettingsGroup QSlider#RumbleStrengthSlider::handle:horizontal,
#RumbleSettingsGroup QSlider#RumbleDurationSlider::handle:horizontal {
    width: 12px;
    height: 12px;
    margin: -4px 0;
    border-radius: 6px;
    border: none;
}
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::groove:horizontal,
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::groove:horizontal { background: rgba(38,52,69,190); border-color: rgba(0,242,254,85); }
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::sub-page:horizontal,
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::sub-page:horizontal { background: #00F2FE; border-radius: 2px; }
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::handle:horizontal,
QWidget[bbTheme="TEAL"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::handle:horizontal { background: #00F2FE; }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::groove:horizontal,
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::groove:horizontal { background: #48484A; border-color: rgba(10,132,255,85); }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::sub-page:horizontal,
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::sub-page:horizontal { background: #0A84FF; border-radius: 2px; }
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::handle:horizontal,
QWidget[bbTheme="GRAPHITE"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::handle:horizontal { background: #0A84FF; }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::groove:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::groove:horizontal { background: #34465B; border-color: rgba(86,196,220,90); }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::sub-page:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::sub-page:horizontal { background: #56C4DC; border-radius: 2px; }
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleStrengthSlider::handle:horizontal,
QWidget[bbTheme="STEEL_AQUA"] #RumbleSettingsGroup QSlider#RumbleDurationSlider::handle:horizontal { background: #56C4DC; }
"""


# Rules formerly bundled into SETTINGS_QSS that intentionally style widgets
# outside the settings page. Keep this small bridge stylesheet on MainWindow
# while the large settings/library/save styles are scoped to their own pages.
SETTINGS_SHARED_QSS = r"""
QFrame#GameMenu QLabel#GameMenuTitle {
    font-size: 16px;
    padding-bottom: 4px;
}
QFrame#GameMenu QPushButton {
    min-height: 36px;
    max-height: 40px;
    padding: 4px 10px;
    font-size: 12px;
}
#SavesPage QLabel#SavesGamepadHelp {
    font-weight: normal;
    font-family: "Segoe UI";
    font-size: 12px;
    padding: 3px 4px;
    background: transparent;
    border: none;
}
QWidget[bbTheme="TEAL"] #SavesPage QLabel#SavesGamepadHelp { color: #E5FFFF; }
QWidget[bbTheme="GRAPHITE"] #SavesPage QLabel#SavesGamepadHelp { color: #F2F2F7; }
QWidget[bbTheme="STEEL_AQUA"] #SavesPage QLabel#SavesGamepadHelp { color: #E1EBF5; }
#AboutPage QLabel#SettingsInfo {
    font-family: "Segoe UI";
    font-size: 12px;
    font-weight: normal;
    padding: 7px 10px;
    margin: 0px;
}

/* Game-page overlays are outside SettingsPage. */
#FullscreenStatusOverlay {
    background: rgba(10, 18, 28, 210);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 160);
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
    font-weight: bold;
}
#FullscreenStatusOverlay {
    font-size: 11px;
    font-weight: normal;
    padding: 3px 8px;
}
QWidget[bbTheme="GRAPHITE"] #FullscreenStatusOverlay { border-color: rgba(10,132,255,180); }
QWidget[bbTheme="STEEL_AQUA"] #FullscreenStatusOverlay { border-color: rgba(86,196,220,180); }

"""


SETTINGS_QSS += r"""
/* Gamepad selection remains visible on audio BBSelect controls, including the
   playback-device selector and nested Genesis/Nestopia options. */
#AudioSettingsPage QComboBox[gamepadSelected="true"] { border-width: 2px; border-style: solid; }
#AudioSettingsPage QComboBox#AudioOutputDeviceCombo[gamepadSelected="true"] { border-width: 1px; border-style: solid; }
#VideoSettingsPage QComboBox#VideoOutputMonitorCombo[gamepadSelected="true"] { border-width: 1px; border-style: solid; }

"""



# General gamepad focus visuals formerly inherited from SETTINGS_QSS by all pages.
# Keep them global, and prepend them to page-local sheets before each page's own
# rules so explicit page selectors retain the same precedence as in the old root QSS.
GAMEPAD_SELECTION_QSS = r"""
QWidget[gamepadSelected="true"] { outline: none; }
QPushButton[gamepadSelected="true"], QComboBox[gamepadSelected="true"],
QSlider[gamepadSelected="true"], QLineEdit[gamepadSelected="true"] {
    outline: none; border-width: 2px; border-style: solid;
}
QWidget[bbTheme="TEAL"] QPushButton[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QComboBox[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QSlider[gamepadSelected="true"],
QWidget[bbTheme="TEAL"] QLineEdit[gamepadSelected="true"] { border-color: #00F2FE; }
QWidget[bbTheme="GRAPHITE"] QPushButton[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QComboBox[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QSlider[gamepadSelected="true"],
QWidget[bbTheme="GRAPHITE"] QLineEdit[gamepadSelected="true"] { border-color: #0A84FF; }
QWidget[bbTheme="STEEL_AQUA"] QPushButton[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QComboBox[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QSlider[gamepadSelected="true"],
QWidget[bbTheme="STEEL_AQUA"] QLineEdit[gamepadSelected="true"] { border-color: #56C4DC; }
QPushButton#ReturnToGameButton[gamepadSelected="true"] {
    border-width: 2px; border-style: solid;
}
"""


# Keep the playback-device BBSelect visually neutral on mouse hover. The base
# Settings rule makes all combo boxes brighter on hover, so restore this control's
# normal 1px themed border here. Its gamepadSelected state is styled separately below.
SETTINGS_QSS += r"""
*[bbTheme="TEAL"] #AudioSettingsPage #AudioOutputDeviceCombo:hover {
    border: 1px solid rgba(0, 242, 254, 75);
}
*[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioOutputDeviceCombo:hover {
    border: 1px solid rgba(10, 132, 255, 80);
}
*[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioOutputDeviceCombo:hover {
    border: 1px solid rgba(86, 196, 220, 85);
}
*[bbTheme="TEAL"] #VideoSettingsPage #VideoOutputMonitorCombo:hover {
    border: 1px solid rgba(0, 242, 254, 75);
}
*[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoOutputMonitorCombo:hover {
    border: 1px solid rgba(10, 132, 255, 80);
}
*[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoOutputMonitorCombo:hover {
    border: 1px solid rgba(86, 196, 220, 85);
}
*[bbTheme="TEAL"] #VideoSettingsPage #VideoOutputRefreshButton:hover,
*[bbTheme="TEAL"] #VideoSettingsPage #VideoOutputRefreshButton:focus,
*[bbTheme="TEAL"] #VideoSettingsPage #VideoOutputRefreshButton[gamepadSelected="true"] { border: 2px solid #00F2FE; }
*[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoOutputRefreshButton:hover,
*[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoOutputRefreshButton:focus,
*[bbTheme="GRAPHITE"] #VideoSettingsPage #VideoOutputRefreshButton[gamepadSelected="true"] { border: 2px solid #0A84FF; }
*[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoOutputRefreshButton:hover,
*[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoOutputRefreshButton:focus,
*[bbTheme="STEEL_AQUA"] #VideoSettingsPage #VideoOutputRefreshButton[gamepadSelected="true"] { border: 2px solid #56C4DC; }
"""

# ===== Audio playback cursor: bright theme color on buttons hover and gamepad selection =====
# The BBSelect gets the bright cursor only from gamepad selection; both compact
# audio action buttons keep the bright theme cursor for mouse hover and gamepad use.
SETTINGS_QSS += r"""
*[bbTheme="TEAL"] #AudioSettingsPage #AudioOutputDeviceCombo[gamepadSelected="true"],
*[bbTheme="TEAL"] #AudioSettingsPage #AudioOutputRefreshButton:hover,
*[bbTheme="TEAL"] #AudioSettingsPage #AudioOutputRefreshButton[gamepadSelected="true"],
*[bbTheme="TEAL"] #AudioSettingsPage #AudioTestButton:hover,
*[bbTheme="TEAL"] #AudioSettingsPage #AudioTestButton[gamepadSelected="true"] {
    border: 2px solid #00F2FE;
}
*[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioOutputDeviceCombo[gamepadSelected="true"],
*[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioOutputRefreshButton:hover,
*[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioOutputRefreshButton[gamepadSelected="true"],
*[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioTestButton:hover,
*[bbTheme="GRAPHITE"] #AudioSettingsPage #AudioTestButton[gamepadSelected="true"] {
    border: 2px solid #0A84FF;
}
*[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioOutputDeviceCombo[gamepadSelected="true"],
*[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioOutputRefreshButton:hover,
*[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioOutputRefreshButton[gamepadSelected="true"],
*[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioTestButton:hover,
*[bbTheme="STEEL_AQUA"] #AudioSettingsPage #AudioTestButton[gamepadSelected="true"] {
    border: 2px solid #56C4DC;
}
"""


# ===== BlackBoxEmu 1.1.7: themed system cheats + compact peripheral notes =====
# Small page-scoped additions; the action buttons mirror the compact Paths rows.
SETTINGS_QSS += r"""
#SystemsSettingsPage QLabel#SystemCheatsStatusLabel,
#SystemsSettingsPage QLabel#SystemCheatsInfoLabel,
#SettingsPage QLabel#LibretroInputDevicesStatusLabel,
#SettingsPage QLabel#LibretroInputDevicesInfoLabel {
    color: #FFFFFF; background: transparent; font-family: "Segoe UI";
    font-size: 11px; font-weight: 400; padding: 0;
}
#SystemsSettingsPage QPushButton#SystemCheatsSettingsButton,
#SettingsPage QPushButton#LibretroInputDevicesSettingsButton {
    min-height: 19px; max-height: 19px; padding: 0px 6px;
    border-radius: 5px; font-family: "Segoe UI"; font-size: 11px;
    font-weight: 600; color: #FFFFFF; outline: none;
}
#SystemsSettingsPage[bbTheme="TEAL"] QPushButton#SystemCheatsSettingsButton,
#SettingsPage[bbTheme="TEAL"] QPushButton#LibretroInputDevicesSettingsButton {
    background: rgba(2,103,106,220); border: 1px solid rgba(0,242,254,70);
}
#SystemsSettingsPage[bbTheme="GRAPHITE"] QPushButton#SystemCheatsSettingsButton,
#SettingsPage[bbTheme="GRAPHITE"] QPushButton#LibretroInputDevicesSettingsButton {
    background: rgba(58,58,60,225); border: 1px solid rgba(255,255,255,35);
}
#SystemsSettingsPage[bbTheme="STEEL_AQUA"] QPushButton#SystemCheatsSettingsButton,
#SettingsPage[bbTheme="STEEL_AQUA"] QPushButton#LibretroInputDevicesSettingsButton {
    background: rgba(24,34,48,235); border: 1px solid rgba(86,196,220,80);
}
/* Mouse hover mirrors the existing Paths/BIOS action buttons: clear 2px
   theme-accent outline. Keyboard/gamepad focus keeps the compact steady border. */
#SystemsSettingsPage[bbTheme="TEAL"] QPushButton#SystemCheatsSettingsButton:hover,
#SettingsPage[bbTheme="TEAL"] QPushButton#LibretroInputDevicesSettingsButton:hover {
    background: rgba(1,78,80,245); border: 2px solid #00F2FE;
}
#SystemsSettingsPage[bbTheme="GRAPHITE"] QPushButton#SystemCheatsSettingsButton:hover,
#SettingsPage[bbTheme="GRAPHITE"] QPushButton#LibretroInputDevicesSettingsButton:hover {
    background: rgba(0,102,204,230); border: 2px solid #0A84FF;
}
#SystemsSettingsPage[bbTheme="STEEL_AQUA"] QPushButton#SystemCheatsSettingsButton:hover,
#SettingsPage[bbTheme="STEEL_AQUA"] QPushButton#LibretroInputDevicesSettingsButton:hover {
    background: rgba(39,77,96,245); border: 2px solid #56C4DC;
}
#SystemsSettingsPage[bbTheme="TEAL"] QPushButton#SystemCheatsSettingsButton:focus,
#SystemsSettingsPage[bbTheme="TEAL"] QPushButton#SystemCheatsSettingsButton[gamepadSelected="true"],
#SettingsPage[bbTheme="TEAL"] QPushButton#LibretroInputDevicesSettingsButton:focus,
#SettingsPage[bbTheme="TEAL"] QPushButton#LibretroInputDevicesSettingsButton[gamepadSelected="true"] {
    border: 1px solid rgba(0,242,254,70); outline: none;
}
#SystemsSettingsPage[bbTheme="GRAPHITE"] QPushButton#SystemCheatsSettingsButton:focus,
#SystemsSettingsPage[bbTheme="GRAPHITE"] QPushButton#SystemCheatsSettingsButton[gamepadSelected="true"],
#SettingsPage[bbTheme="GRAPHITE"] QPushButton#LibretroInputDevicesSettingsButton:focus,
#SettingsPage[bbTheme="GRAPHITE"] QPushButton#LibretroInputDevicesSettingsButton[gamepadSelected="true"] {
    border: 1px solid rgba(255,255,255,35); outline: none;
}
#SystemsSettingsPage[bbTheme="STEEL_AQUA"] QPushButton#SystemCheatsSettingsButton:focus,
#SystemsSettingsPage[bbTheme="STEEL_AQUA"] QPushButton#SystemCheatsSettingsButton[gamepadSelected="true"],
#SettingsPage[bbTheme="STEEL_AQUA"] QPushButton#LibretroInputDevicesSettingsButton:focus,
#SettingsPage[bbTheme="STEEL_AQUA"] QPushButton#LibretroInputDevicesSettingsButton[gamepadSelected="true"] {
    border: 1px solid rgba(86,196,220,80); outline: none;
}
"""

# Lightweight chrome styles are kept on SettingsPanel, while the large per-control
# stylesheet is installed only on the active settings tab. This lets SettingsPanel's
# tab strip and bottom action buttons retain their exact styles without making every
# hidden tab participate in every style-polish pass.
def _iter_qss_rule_blocks(qss):
    """Yield top-level (selector text, declaration text) pairs from Qt QSS."""
    text = str(qss or "")
    length = len(text)
    pos = 0
    while pos < length:
        while pos < length:
            if text[pos].isspace():
                pos += 1
                continue
            if text.startswith("/*", pos):
                end = text.find("*/", pos + 2)
                pos = length if end < 0 else end + 2
                continue
            break
        if pos >= length:
            break
        brace = text.find("{", pos)
        if brace < 0:
            break
        selectors = text[pos:brace].strip()
        depth = 1
        end = brace + 1
        while end < length and depth:
            if text.startswith("/*", end):
                comment_end = text.find("*/", end + 2)
                end = length if comment_end < 0 else comment_end + 2
                continue
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
            end += 1
        if depth:
            break
        declarations = text[brace + 1:end - 1].strip()
        if selectors and declarations:
            yield selectors, declarations
        pos = end


def stabilize_gamepad_selection_qss(qss):
    """Remove selection-only geometry changes from a Settings stylesheet.

    A thicker QSS border changes some controls' sizeHint while the cursor moves,
    which makes form rows jump. The bright outline is painted by a transparent
    sibling overlay instead. Hover-only rules and every non-selection rule remain
    byte-for-byte equivalent in meaning; only gamepadSelected declarations that
    can change control geometry are stripped.
    """
    stable_rules = []
    geometry_properties = {
        'border', 'border-width', 'border-style',
        'border-top', 'border-right', 'border-bottom', 'border-left',
        'border-top-width', 'border-right-width', 'border-bottom-width', 'border-left-width',
        'border-top-style', 'border-right-style', 'border-bottom-style', 'border-left-style',
        'padding', 'padding-top', 'padding-right', 'padding-bottom', 'padding-left',
        'margin', 'margin-top', 'margin-right', 'margin-bottom', 'margin-left',
        'min-width', 'max-width', 'min-height', 'max-height', 'width', 'height',
    }
    for selector_group, declarations in _iter_qss_rule_blocks(qss):
        selectors = _split_qss_selector_list(selector_group)
        selected = [selector for selector in selectors if re.search(
            r"\[\s*gamepadSelected\s*=\s*['\"]?true['\"]?\s*\]", selector, re.I
        )]
        ordinary = [selector for selector in selectors if selector not in selected]
        # Preserve grouped ordinary/hover rules so this stays lightweight on each
        # settings-tab activation. A selector that changes the control's own
        # border while selected is emitted with geometry-neutral declarations.
        if ordinary:
            stable_rules.append(",\n".join(ordinary) + " {\n" + declarations + "\n}")
        if selected:
            kept = []
            for declaration in declarations.split(';'):
                declaration = declaration.strip()
                if not declaration or ':' not in declaration:
                    continue
                prop, value = declaration.split(':', 1)
                prop = prop.strip().lower()
                value = value.strip()
                if prop in geometry_properties:
                    continue
                kept.append(f"{prop}: {value}")
            if kept:
                stable_rules.append(",\n".join(selected) + " {\n    " + ";\n    ".join(kept) + ";\n}")
    return "\n".join(stable_rules) + "\n"


def _make_settings_chrome_qss():
    """Keep only tab-strip and bottom-action selectors on the SettingsPanel."""
    kept = []
    action_ids = ("#SaveSettingsButton", "#ResetSettingsButton", "#ReturnToGameButton")
    for selector_group, declarations in _iter_qss_rule_blocks(SETTINGS_QSS):
        selected = []
        # QSS groups can mix tab/action selectors with page selectors. Split groups
        # so the chrome sheet never carries rules for every child control.
        for selector in (part.strip() for part in selector_group.split(",")):
            if (
                "#SettingsTabs" in selector
                or "QTabBar::tab" in selector
                or "QTabBar:focus" in selector
                or any(button_id in selector for button_id in action_ids)
            ):
                selected.append(selector)
        if selected:
            kept.append(",\n".join(selected) + " {\n" + declarations + "\n}")
    return "\n".join(kept) + "\n"


SETTINGS_CHROME_QSS = _make_settings_chrome_qss()



def _split_qss_selector_list(selector_group):
    """Split a QSS selector list on commas outside quotes/attribute brackets."""
    text = str(selector_group or "")
    result = []
    start = 0
    square_depth = 0
    paren_depth = 0
    quote = None
    escaped = False
    for index, char in enumerate(text):
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
        elif char == "[":
            square_depth += 1
        elif char == "]" and square_depth:
            square_depth -= 1
        elif char == "(":
            paren_depth += 1
        elif char == ")" and paren_depth:
            paren_depth -= 1
        elif char == "," and square_depth == 0 and paren_depth == 0:
            item = text[start:index].strip()
            if item:
                result.append(item)
            start = index + 1
    tail = text[start:].strip()
    if tail:
        result.append(tail)
    return result


def _settings_selector_bucket(selector):
    """Return the smallest safe owner for one selector from SETTINGS_QSS.

    The historical stylesheet contained rules for all four real Settings tabs,
    plus the tab strip and global controller focus. Attaching that entire 78 KB
    string to one tab forced Qt to parse/style unrelated controls on every first
    visit. The ownership map below keeps each rule with its actual widget tree.
    """
    selector = re.sub(r"/\*.*?\*/", "", str(selector or ""), flags=re.S).strip()
    if not selector:
        return "shared"
    if any(token in selector for token in (
        "#SettingsTabs", "QTabBar::tab", "QTabBar:focus",
        "#SaveSettingsButton", "#ResetSettingsButton", "#ReturnToGameButton",
    )):
        return "chrome"
    if any(token in selector for token in (
        "#VideoSettingsPage", "#VideoSettingsContent", "#VideoSettingsScroll",
        "#GenesisVideoOptionsBox", "#ShaderGroupBox", "#ShaderComboBox",
        "#ShaderInfoLabel", "#ShaderFolderButton", "#ShaderScanButton",
        "#IntegerScaling", "#Overscan", "#AspectRatioCombo", "#VideoResolutionCombo",
        "#MgbaAdvancedVideoSection",
    )):
        return "video"
    if any(token in selector for token in (
        "#AudioSettingsPage", "#AudioSettingsContent", "#AudioSettingsScroll",
        "#GenesisAudio", "#NestopiaAudio", "#AudioFilter", "#Volume",
        "#StereoSeparation", "#Lowpass", "#AudioEQ", "#Psg", "#FMPreamp",
        "#CDDAVolume", "#PCMVolume", "#SoundEnabled",
        "#MgbaAdvancedAudioSection",
    )):
        return "audio"
    if any(token in selector for token in (
        "#SystemsSettingsPage", "#PathsSettingsSectionContent", "#SystemsSettingsContent", "#SystemsSettingsScroll",
        "#MgbaAdvancedSystemSection", "#GenesisSystem", "#Nestopia", "#Bsnes", "#CoreOption", "#Region",
        "#EngineCombo", "#SystemCombo", "#BiosFolderButton", "#BiosResetButton",
    )):
        return "systems"
    if any(token in selector for token in (
        "#ControlsContent", "#ControllerGroup", "#StickSettingsGroup",
        "#RumbleSettingsGroup", "#ControlHeader", "#ControlAction", "#KeyCap",
        "#ControllerCap", "#RemapButton", "#SettingsPage",
    )):
        return "controls"
    # These selectors already exist on MainWindow's small GAMEPAD_SELECTION_QSS
    # layer. Duplicating them on every page only creates extra cascade work.
    if "gamepadSelected" in selector:
        return "global_focus"
    return "shared"



# Для путей используется компактная локальная таблица стилей, которая
# подключается только при открытии системных настроек.
SYSTEM_PATHS_FOLDOUT_QSS = r"""
#SystemPathsSection QPushButton#AdvancedSettingsDisclosure {
    background: transparent; color: #FFFFFF; border: 1px solid transparent;
    border-radius: 4px; padding: 1px 3px; text-align: left;
    font-family: "Segoe UI"; font-size: 12px; font-weight: 600; min-height: 18px;
}
#SystemPathsSection QLabel#AdvancedSettingsCategory {
    color: #FFFFFF; background: transparent; font-family: "Segoe UI";
    font-size: 10px; font-weight: 500; padding: 0 3px;
}
#SystemPathsSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:hover,
#SystemPathsSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:focus,
#SystemPathsSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(2, 70, 73, 70); border: 2px solid #00F2FE; padding: 0px 2px;
}
#SystemPathsSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:hover,
#SystemPathsSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:focus,
#SystemPathsSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(58, 58, 60, 80); border: 2px solid #0A84FF; padding: 0px 2px;
}
#SystemPathsSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:hover,
#SystemPathsSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:focus,
#SystemPathsSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(48, 66, 88, 80); border: 2px solid #56C4DC; padding: 0px 2px;
}
#SystemPathsSection QPushButton#AdvancedSettingsDisclosure:disabled {
    color: #77838E; background: transparent; border-color: transparent;
}
"""

SYSTEM_PATHS_SECTION_QSS = r"""
#PathsSettingsSectionContent QLabel {color:#FFFFFF;font-size:13px;font-weight:600;background:transparent;}
#PathsSettingsSectionContent QLineEdit {min-height:21px;max-height:21px;padding:0px 8px;color:#FFFFFF;font-size:12px;font-weight:600;border-radius:5px;}
#PathsSettingsSectionContent QPushButton {min-height:21px;max-height:21px;padding:0px 7px;color:#FFFFFF;border:1px solid rgba(0,242,254,70);font-size:12px;font-weight:700;border-radius:5px;}
#PathsSettingsSectionContent QLabel#PathsHelpLabel {color:#A7B7C2;font-size:11px;font-weight:normal;background:transparent;}
#PathsSettingsSectionContent[bbTheme="TEAL"] QLineEdit {background:rgba(10,35,42,230);color:#EAFBFF;border:1px solid rgba(0,242,254,90);}
#PathsSettingsSectionContent[bbTheme="GRAPHITE"] QLineEdit {background:rgba(35,35,38,235);color:#F2F2F7;border:1px solid rgba(10,132,255,95);}
#PathsSettingsSectionContent[bbTheme="STEEL_AQUA"] QLineEdit {background:rgba(28,42,57,235);color:#F3F7FB;border:1px solid rgba(86,196,220,100);}
#PathsSettingsSectionContent[bbTheme="TEAL"] QPushButton {background:rgba(2,103,106,220);border-color:rgba(0,242,254,70);}
#PathsSettingsSectionContent[bbTheme="GRAPHITE"] QPushButton {background:rgba(58,58,60,225);border-color:rgba(255,255,255,35);}
#PathsSettingsSectionContent[bbTheme="STEEL_AQUA"] QPushButton {background:rgba(24,34,48,235);border-color:rgba(86,196,220,80);}
#PathsSettingsSectionContent[bbTheme="TEAL"] QPushButton:hover {background:rgba(1,78,80,245);border:2px solid #00F2FE;}
#PathsSettingsSectionContent[bbTheme="GRAPHITE"] QPushButton:hover {background:rgba(0,102,204,230);border:2px solid #0A84FF;}
#PathsSettingsSectionContent[bbTheme="STEEL_AQUA"] QPushButton:hover {background:rgba(39,77,96,245);border:2px solid #56C4DC;}
"""



# ===== BSNES-ONLY COMPACT PERCENTAGE SLIDERS =====
# Applied only to the two native sliders, not to the complete Video tab.
BSNES_COMPACT_SLIDERS_QSS = r"""
QSlider#BsnesLuminanceSlider, QSlider#BsnesSaturationSlider {
    min-height: 12px; max-height: 12px; background: transparent; border: none; padding: 0;
}
QSlider#BsnesLuminanceSlider:focus, QSlider#BsnesSaturationSlider:focus { border: none; }
QSlider#BsnesLuminanceSlider::groove:horizontal, QSlider#BsnesSaturationSlider::groove:horizontal {
    height: 4px; border: none; border-radius: 2px;
}
QSlider#BsnesLuminanceSlider::sub-page:horizontal, QSlider#BsnesSaturationSlider::sub-page:horizontal {
    border: none; border-radius: 2px;
}
QSlider#BsnesLuminanceSlider::handle:horizontal, QSlider#BsnesSaturationSlider::handle:horizontal {
    width: 12px; height: 12px; margin: -4px 0; border: none; border-radius: 6px;
}
QSlider#BsnesLuminanceSlider[bbTheme="TEAL"]::groove:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="TEAL"]::groove:horizontal { background: #263445; }
QSlider#BsnesLuminanceSlider[bbTheme="TEAL"]::sub-page:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="TEAL"]::sub-page:horizontal,
QSlider#BsnesLuminanceSlider[bbTheme="TEAL"]::handle:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="TEAL"]::handle:horizontal { background: #00F2FE; }
QSlider#BsnesLuminanceSlider[bbTheme="GRAPHITE"]::groove:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="GRAPHITE"]::groove:horizontal { background: #48484A; }
QSlider#BsnesLuminanceSlider[bbTheme="GRAPHITE"]::sub-page:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="GRAPHITE"]::sub-page:horizontal,
QSlider#BsnesLuminanceSlider[bbTheme="GRAPHITE"]::handle:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="GRAPHITE"]::handle:horizontal { background: #0A84FF; }
QSlider#BsnesLuminanceSlider[bbTheme="STEEL_AQUA"]::groove:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="STEEL_AQUA"]::groove:horizontal { background: #34465B; }
QSlider#BsnesLuminanceSlider[bbTheme="STEEL_AQUA"]::sub-page:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="STEEL_AQUA"]::sub-page:horizontal,
QSlider#BsnesLuminanceSlider[bbTheme="STEEL_AQUA"]::handle:horizontal,
QSlider#BsnesSaturationSlider[bbTheme="STEEL_AQUA"]::handle:horizontal { background: #56C4DC; }
"""



def _compact_qss(qss):
    """Minify generated page QSS without changing selectors or declarations.

    Whitespace is retained where it separates selector/value tokens and inside
    quoted strings. Comments and formatting whitespace are removed so the lazy
    per-tab sheets stay within their measured size budgets.
    """
    text = str(qss or "")
    output = []
    quote = None
    escaped = False
    pending_space = False
    index = 0
    no_space_before = frozenset("{},:;)>!")
    no_space_after = frozenset("{(:,;>")

    while index < len(text):
        char = text[index]
        if quote is not None:
            output.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue

        if text.startswith("/*", index):
            comment_end = text.find("*/", index + 2)
            if comment_end < 0:
                # Preserve malformed trailing comments so validation can catch
                # the same parse error instead of silently repairing source.
                output.append(text[index:])
                break
            pending_space = True
            index = comment_end + 2
            continue

        if char in ("'", '"'):
            if pending_space and output and output[-1] not in no_space_after:
                output.append(" ")
            pending_space = False
            quote = char
            output.append(char)
            index += 1
            continue

        if char.isspace():
            pending_space = True
            index += 1
            continue

        if pending_space and output and output[-1] not in no_space_after and char not in no_space_before:
            output.append(" ")
        pending_space = False
        output.append(char)
        index += 1

    return "".join(output).strip()


# Compact local and shared generated sheets after preserving their token spacing.
BSNES_COMPACT_SLIDERS_QSS = _compact_qss(BSNES_COMPACT_SLIDERS_QSS) + "\n"
GAMEPAD_SELECTION_QSS = _compact_qss(GAMEPAD_SELECTION_QSS) + "\n"


def _make_settings_page_qss():
    """Partition QSS declarations by tab, splitting mixed selector groups safely."""
    buckets = {"video": [], "audio": [], "controls": [], "systems": [], "shared": []}
    counts = {key: 0 for key in buckets}
    unowned = []
    for selector_group, declarations in _iter_qss_rule_blocks(SETTINGS_QSS):
        per_bucket = {}
        for selector in _split_qss_selector_list(selector_group):
            owner = _settings_selector_bucket(selector)
            if owner in buckets:
                per_bucket.setdefault(owner, []).append(selector)
                counts[owner] += 1
                if owner == "shared":
                    unowned.append(selector)
        for owner, selectors in per_bucket.items():
            # Group same-owner selectors before writing declarations so a common
            # declaration isn't repeated for every selector in a rule list.
            buckets[owner].append(",\n".join(selectors) + " {\n" + declarations + "\n}")
    shared_text = "\n".join(buckets["shared"])
    result = {}
    for key in ("video", "audio", "controls", "systems"):
        page_qss = "\n".join(([shared_text] if shared_text else []) + buckets[key])
        result[key] = _compact_qss(page_qss) + "\n"
    # Для элементов путей используется отдельная локальная таблица стилей; отдельной страницы путей больше нет.
    result["paths"] = SYSTEM_PATHS_SECTION_QSS.strip() + "\n"
    # Keep diagnostics importable for tests and the project auditor without a UI.
    _SETTINGS_QSS_ROUTING_COUNTS = dict(counts)
    _SETTINGS_QSS_UNOWNED_SELECTORS = tuple(unowned)
    return result, _SETTINGS_QSS_ROUTING_COUNTS, _SETTINGS_QSS_UNOWNED_SELECTORS


SETTINGS_PAGE_QSS, SETTINGS_QSS_ROUTING_COUNTS, SETTINGS_QSS_UNOWNED_SELECTORS = _make_settings_page_qss()


# Dedicated local stylesheet: keeps the Audio page lazy-QSS budget intact.
MGBA_SYSTEM_FOLDOUT_QSS = r"""
#MgbaAdvancedSystemSection { background: transparent; border: none; }
#MgbaAdvancedSystemSection QPushButton#AdvancedSettingsDisclosure {
    background: transparent; background-image: none; color: #FFFFFF;
    border: 1px solid transparent; border-radius: 6px; padding: 1px 6px;
    text-align: left; font-family: "Segoe UI"; font-size: 12px;
    font-weight: 700; min-height: 22px; max-height: 22px; outline: none;
}
#MgbaAdvancedSystemSection QLabel#AdvancedSettingsCategory {
    color: #FFFFFF; background: transparent; font-family: "Segoe UI";
    font-size: 10px; font-weight: 600; padding: 0 4px;
}
#MgbaAdvancedSystemSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:hover,
#MgbaAdvancedSystemSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:focus,
#MgbaAdvancedSystemSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] { background: rgba(0,229,234,24); border: 1px solid rgba(0,242,254,150); }
#MgbaAdvancedSystemSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:hover,
#MgbaAdvancedSystemSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:focus,
#MgbaAdvancedSystemSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] { background: rgba(10,132,255,24); border: 1px solid rgba(10,132,255,155); }
#MgbaAdvancedSystemSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:hover,
#MgbaAdvancedSystemSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:focus,
#MgbaAdvancedSystemSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] { background: rgba(86,196,220,24); border: 1px solid rgba(86,196,220,160); }
"""


# Dedicated local stylesheet for the mGBA Video foldout.
MGBA_VIDEO_FOLDOUT_QSS = r"""
#MgbaAdvancedVideoSection { background: transparent; border: none; }
#MgbaAdvancedVideoSection QPushButton#AdvancedSettingsDisclosure {
    background: transparent; background-image: none; color: #FFFFFF;
    border: 1px solid transparent; border-radius: 6px; padding: 1px 6px;
    text-align: left; font-family: "Segoe UI"; font-size: 12px;
    font-weight: 700; min-height: 22px; max-height: 22px; outline: none;
}
#MgbaAdvancedVideoSection QLabel#AdvancedSettingsCategory {
    color: #FFFFFF; background: transparent; font-family: "Segoe UI";
    font-size: 10px; font-weight: 600; padding: 0 4px;
}
#MgbaAdvancedVideoSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:hover,
#MgbaAdvancedVideoSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:focus,
#MgbaAdvancedVideoSection[bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(0, 229, 234, 24); border: 1px solid rgba(0, 242, 254, 150);
}
#MgbaAdvancedVideoSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:hover,
#MgbaAdvancedVideoSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:focus,
#MgbaAdvancedVideoSection[bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(10, 132, 255, 24); border: 1px solid rgba(10, 132, 255, 155);
}
#MgbaAdvancedVideoSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:hover,
#MgbaAdvancedVideoSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:focus,
#MgbaAdvancedVideoSection[bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(86, 196, 220, 24); border: 1px solid rgba(86, 196, 220, 160);
}
"""


# Shared compact visual language for core selector cards and their direct
# option surfaces. Settings appear immediately below the selected card; there
# is intentionally no second collapsible/disclosure row.
CORE_SETTINGS_CARD_QSS = r"""
QWidget[coreSettingsCardPanel="true"] { background: transparent; border: none; }
QWidget[coreSettingsCardPanel="true"] QPushButton#CoreSettingsCard {
    color: #FFFFFF; background: rgba(2, 70, 73, 180);
    border: 1px solid rgba(0, 242, 254, 82); border-radius: 9px;
    padding: 3px 5px; text-align: center; font-family: "Segoe UI";
    font-size: 10px; font-weight: 700; min-height: 34px; max-height: 38px;
    outline: none; background-image: none;
}
QFrame[coreSettingsOptionsSurface="true"] {
    border-radius: 10px; background-color: rgba(2, 70, 73, 145);
    border: 1px solid rgba(0, 242, 254, 72);
}
QFrame[coreSettingsOptionsSurface="true"][bbTheme="TEAL"] {
    /* Match the existing Teal settings surface; cyan remains an accent only. */
    background-color: rgba(2, 70, 73, 150); border-color: rgba(0, 242, 254, 85);
}
QFrame[coreSettingsOptionsSurface="true"][bbTheme="GRAPHITE"] {
    /* Match the existing Graphite settings-group fill; blue remains an accent only. */
    background-color: rgba(58,58,60,170); border-color: rgba(10, 132, 255, 90);
}
QFrame[coreSettingsOptionsSurface="true"][bbTheme="STEEL_AQUA"] {
    /* Match the existing Steel Aqua settings surface; cyan remains an accent only. */
    background-color: rgba(24, 34, 48, 180); border-color: rgba(86, 196, 220, 92);
}
QWidget[coreSettingsCardPanel="true"][bbTheme="TEAL"] QPushButton#CoreSettingsCard {
    color: #F4FFFF; background: rgba(2, 70, 73, 190); border-color: rgba(0, 242, 254, 85);
}
QWidget[coreSettingsCardPanel="true"][bbTheme="TEAL"] QPushButton#CoreSettingsCard:checked {
    color: #FFFFFF; background: rgba(1, 91, 94, 245); border: 2px solid #00F2FE;
}
QWidget[coreSettingsCardPanel="true"][bbTheme="TEAL"] QPushButton#CoreSettingsCard:hover {
    background: rgba(1, 91, 94, 230); border-color: #00F2FE;
}
QWidget[coreSettingsCardPanel="true"][bbTheme="GRAPHITE"] QPushButton#CoreSettingsCard {
    color: #F2F2F7; background: rgba(48, 48, 51, 230); border-color: rgba(255, 255, 255, 55);
}
QWidget[coreSettingsCardPanel="true"][bbTheme="GRAPHITE"] QPushButton#CoreSettingsCard:checked {
    color: #FFFFFF; background: rgba(35, 75, 112, 245); border: 2px solid #0A84FF;
}
QWidget[coreSettingsCardPanel="true"][bbTheme="GRAPHITE"] QPushButton#CoreSettingsCard:hover {
    background: rgba(55, 65, 82, 240); border-color: #0A84FF;
}
QWidget[coreSettingsCardPanel="true"][bbTheme="STEEL_AQUA"] QPushButton#CoreSettingsCard {
    color: #E1EBF5; background: rgba(26, 36, 51, 230); border-color: rgba(86, 196, 220, 80);
}
QWidget[coreSettingsCardPanel="true"][bbTheme="STEEL_AQUA"] QPushButton#CoreSettingsCard:checked {
    color: #FFFFFF; background: rgba(48, 66, 88, 245); border: 2px solid #56C4DC;
}
QWidget[coreSettingsCardPanel="true"][bbTheme="STEEL_AQUA"] QPushButton#CoreSettingsCard:hover {
    background: rgba(39, 77, 96, 245); border-color: #56C4DC;
}
QWidget[coreSettingsCardPanel="true"] QPushButton#CoreSettingsCard:disabled {
    color: #7C8791; background: rgba(30, 37, 45, 115); border-color: rgba(120, 132, 145, 45);
}
QWidget[coreSettingsCardPanel="true"] QLabel#CoreSettingsCardsHeading {
    color: #FFFFFF; background: transparent; font-size: 10px; font-weight: 800; letter-spacing: 1px;
}
QWidget[coreSettingsCardPanel="true"] QLabel#CoreSettingsCardsSubtitle,
QWidget[coreSettingsCardPanel="true"] QLabel#CoreSettingsEmptyState {
    color: #A7B7C2; background: transparent; font-size: 10px; font-weight: 500;
}
"""


CORE_SETTINGS_FOLDOUT_QSS = r"""
QWidget[coreSettingsFoldout="true"] { background: transparent; border: none; }
QWidget[coreSettingsFoldout="true"] QPushButton#AdvancedSettingsDisclosure {
    background: transparent; background-image: none; color: #FFFFFF;
    border: 1px solid transparent; border-radius: 6px; padding: 1px 7px;
    text-align: left; font-family: "Segoe UI"; font-size: 12px;
    font-weight: 700; min-height: 22px; max-height: 22px; outline: none;
}
QWidget[coreSettingsFoldout="true"] QLabel#AdvancedSettingsCategory {
    color: #FFFFFF; background: transparent; font-family: "Segoe UI";
    font-size: 10px; font-weight: 600; padding: 0 5px;
}
QWidget[coreSettingsFoldout="true"][bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:hover,
QWidget[coreSettingsFoldout="true"][bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure:focus,
QWidget[coreSettingsFoldout="true"][bbTheme="TEAL"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(0, 229, 234, 24); border: 1px solid rgba(0, 242, 254, 155);
}
QWidget[coreSettingsFoldout="true"][bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:hover,
QWidget[coreSettingsFoldout="true"][bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure:focus,
QWidget[coreSettingsFoldout="true"][bbTheme="GRAPHITE"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(10, 132, 255, 24); border: 1px solid rgba(10, 132, 255, 160);
}
QWidget[coreSettingsFoldout="true"][bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:hover,
QWidget[coreSettingsFoldout="true"][bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure:focus,
QWidget[coreSettingsFoldout="true"][bbTheme="STEEL_AQUA"] QPushButton#AdvancedSettingsDisclosure[gamepadSelected="true"] {
    background: rgba(86, 196, 220, 24); border: 1px solid rgba(86, 196, 220, 165);
}
QWidget[coreSettingsFoldout="true"] QPushButton#AdvancedSettingsDisclosure:disabled {
    color: #77838E; background: transparent; border-color: transparent;
}
"""
