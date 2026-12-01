"""Theme QSS definitions and theme-specific additions (verbatim CSS)."""

# gui/styles.py

# Тема 1: Бирюзовая (Teal)
THEME_TEAL = """
    #CentralWidget { background-color: #1F2937; border-radius: 12px; }
    #TitleBar { background-color: #111827; border-top-left-radius: 12px; border-top-right-radius: 12px; }
    #TitleLabel { color: #FFFFFF; font-weight: bold; font-size: 12px; letter-spacing: 1px; }
    #TitleBtn, #CloseBtn { background: transparent; color: #FFFFFF; border: none; width: 30px; height: 25px; font-weight: bold; }
    #TitleBtn:hover { background-color: rgba(255, 255, 255, 0.2); }
    #CloseBtn:hover { background-color: #E11D48; border-top-right-radius: 12px; }
    #BodyWidget { background-color: #111827; border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }
    #SideBar { background-color: #038387; border-radius: 8px; }
    #NavBtn {
        background-color: #02676A;
        color: #FFFFFF;
        border: none;
        padding: 10px 15px;
        border-radius: 6px;
        font-weight: bold;
        text-align: left;
        font-size: 13px;
    }
    #NavBtn:hover { background-color: #014E50; }
    #NavBtn:pressed { background-color: #02565A; }

    #StatusLabel { color: #9CA3AF; font-size: 11px; padding-left: 5px; }
    #ControlsInfo { color: #E5E7EB; font-size: 13px; padding: 10px; }
    #ScreenLabel { background-color: #000000; border: none; border-radius: 6px; }
    #VramLabel { background-color: #050B14; border: 1px solid #038387; border-radius: 6px; }
    #KeyTester {
        color: #00F2FE; font-size: 14px; font-weight: bold;
        background-color: #1F2937; padding: 12px; border-radius: 6px; border: 1px solid #038387;
    }
"""

# Тема 2: Graphite
THEME_GRAPHITE = """
    #CentralWidget { background-color: #1C1C1E; border-radius: 12px; border: 1px solid #3A3A3C; }
    #TitleBar { background-color: #2C2C2E; border-top-left-radius: 12px; border-top-right-radius: 12px; }
    #TitleLabel { color: #F2F2F7; font-weight: bold; font-size: 12px; letter-spacing: 0.5px; }
    #TitleBtn, #CloseBtn { background: transparent; color: #8E8E93; border: none; width: 30px; height: 25px; font-weight: bold; }
    #TitleBtn:hover { background-color: rgba(255, 255, 255, 0.1); color: #FFFFFF; }
    #CloseBtn:hover { background-color: #FF453A; color: white; border-top-right-radius: 12px; }
    #BodyWidget { background-color: #1C1C1E; border-bottom-left-radius: 12px; border-bottom-right-radius: 12px; }
    #SideBar { background-color: #2C2C2E; border-radius: 8px; border: 1px solid #3A3A3C; }
    #NavBtn {
        background-color: #3A3A3C;
        color: #F2F2F7;
        border: none;
        padding: 10px 15px;
        border-radius: 6px;
        font-weight: bold;
        text-align: left;
        font-size: 13px;
    }
    #NavBtn:hover { background-color: #0A84FF; color: #FFFFFF; }
    #NavBtn:pressed { background-color: #0066CC; }

    #StatusLabel { color: #8E8E93; font-size: 11px; padding-left: 5px; }
    #ControlsInfo { color: #F2F2F7; font-size: 13px; padding: 10px; }
    #ScreenLabel { background-color: #000000; border: none; border-radius: 8px; }
    #VramLabel { background-color: #000000; border: 1px solid #0A84FF; border-radius: 8px; }
    #KeyTester {
        color: #0A84FF; font-size: 14px; font-weight: bold;
        background-color: #2C2C2E; padding: 12px; border-radius: 8px; border: 1px solid #3A3A3C;
    }
"""

# Тема 3: Steel Aqua (Стальной + Аква-голубой)

THEME_STEEL_AQUA = """
    #CentralWidget {
    background-color: #1A2433;
    border: 1px solid #2A3A4E;
    border-radius: 8px;
    }

    #TitleBar {
    background-color: #1A2433;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    }

    #TitleLabel {
    color: #E1EBF5;
    font-weight: bold;
    font-size: 13px;
    }

    #TitleBtn {
    background-color: transparent;
    color: #E1EBF5;
    border: none;
    font-size: 14px;
    width: 25px;
    height: 25px;
    }

    #TitleBtn:hover {
    background-color: #2A3A4E;
    border-radius: 4px;
    }

    #CloseBtn {
    background-color: transparent;
    color: #E1EBF5;
    border: none;
    font-size: 14px;
    width: 25px;
    height: 25px;
    }

    #CloseBtn:hover {
    background-color: #C0392B;
    color: #FFFFFF;
    border-radius: 4px;
    }

    #SideBar {
    background-color: #2A3A4E;
    border-radius: 6px;
    }

    #NavBtn {
    background-color: #1A2433;
    color: #E1EBF5;
    border: 1px solid #2A3A4E;
    border-radius: 5px;
    padding: 5px 8px;
    min-height: 26px;
    max-height: 30px;
    text-align: left;
    font-size: 12px;
    }

    #NavBtn:hover {
    background-color: #3B4D66;
    color: #FFFFFF;
    }

    #StatusLabel {
    color: #B1BFCF;
    font-size: 11px;
    padding: 4px;
    }

    #ControlsInfo {
    color: #E1EBF5;
    font-size: 12px;
    }

    #KeyTester {
    color: #B1BFCF;
    font-size: 12px;
    background-color: #2A3A4E;
    padding: 6px;
    border-radius: 4px;
    }

    #GameMenu {
    background-color: #1A2433;
    border: 1px solid #2A3A4E;
    border-radius: 8px;
    }

    #GameMenuTitle {
    color: #E1EBF5;
    font-size: 14px;
    font-weight: bold;
    }
"""

# BlackBoxEmu game-menu overlay.
# Отдельный стиль для каждой темы. Renderer и ScreenLabel не изменяются.
# Меню полупрозрачное, а цвета/акцент соответствуют выбранной теме.

THEME_TEAL += """
QFrame#GameMenu {
    background-color: rgba(3, 131, 135, 237);
    border: 1px solid rgba(0, 242, 254, 190);
    border-radius: 12px;
}
QLabel#GameMenuTitle {
    color: #FFFFFF;
    font-size: 15px;
    font-weight: bold;
    padding-bottom: 6px;
}
QLabel#GameMenuStatus { color: #A8CBD0; background: transparent; padding: 5px; }
QFrame#GameMenu QPushButton {
    background-color: rgba(2, 70, 73, 240);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 55);
    border-radius: 7px;
    min-height: 34px;
    padding: 5px 9px;
    font-size: 12px;
    font-weight: bold;
}
QFrame#GameMenu QPushButton:hover {
    background-color: rgba(1, 91, 94, 247);
    border: 1px solid rgba(0, 242, 254, 205);
    color: #FFFFFF;
}
QFrame#GameMenu QPushButton:pressed {
    background-color: rgba(1, 54, 56, 250);
}
QFrame#GameMenu QPushButton:focus {
    outline: none;
}
QFrame#GameMenu QPushButton[menuSelected="true"] {
    background-color: rgba(1, 72, 75, 250);
    border: 2px solid #00F2FE;
    color: #FFFFFF;
}
"""

THEME_GRAPHITE += """
QFrame#GameMenu {
    background-color: rgba(44, 44, 46, 239);
    border: 1px solid rgba(10, 132, 255, 185);
    border-radius: 12px;
}
QLabel#GameMenuTitle {
    color: #F2F2F7;
    font-size: 15px;
    font-weight: bold;
    padding-bottom: 6px;
}
QLabel#GameMenuStatus { color: #AAB7C7; background: transparent; padding: 5px; }
QFrame#GameMenu QPushButton {
    background-color: rgba(43, 43, 45, 244);
    color: #F2F2F7;
    border: 1px solid rgba(255, 255, 255, 45);
    border-radius: 7px;
    min-height: 34px;
    padding: 5px 9px;
    font-size: 12px;
    font-weight: bold;
}
QFrame#GameMenu QPushButton:hover {
    background-color: rgba(55, 55, 58, 249);
    color: #FFFFFF;
    border: 1px solid rgba(10, 132, 255, 175);
}
QFrame#GameMenu QPushButton:pressed {
    background-color: rgba(20, 20, 22, 250);
}
QFrame#GameMenu QPushButton:focus {
    outline: none;
}
QFrame#GameMenu QPushButton[menuSelected="true"] {
    background-color: rgba(35, 75, 112, 250);
    border: 2px solid #0A84FF;
    color: #FFFFFF;
}
"""

THEME_STEEL_AQUA += """
QFrame#GameMenu {
    background-color: rgba(42, 58, 78, 239);
    border: 1px solid rgba(86, 196, 220, 190);
    border-radius: 12px;
}
QLabel#GameMenuTitle {
    color: #E1EBF5;
    font-size: 15px;
    font-weight: bold;
    padding-bottom: 6px;
}
QLabel#GameMenuStatus { color: #B1BFCF; background: transparent; padding: 5px; }
QFrame#GameMenu QPushButton {
    background-color: rgba(24, 34, 48, 244);
    color: #E1EBF5;
    border: 1px solid rgba(177, 191, 207, 55);
    border-radius: 7px;
    min-height: 34px;
    padding: 5px 9px;
    font-size: 12px;
    font-weight: bold;
}
QFrame#GameMenu QPushButton:hover {
    background-color: rgba(48, 66, 88, 249);
    color: #FFFFFF;
    border: 1px solid rgba(86, 196, 220, 185);
}
QFrame#GameMenu QPushButton:pressed {
    background-color: rgba(14, 23, 34, 250);
}
QFrame#GameMenu QPushButton:focus {
    outline: none;
}
QFrame#GameMenu QPushButton[menuSelected="true"] {
    background-color: rgba(39, 77, 96, 250);
    border: 2px solid #56C4DC;
    color: #FFFFFF;
}
"""


# Selected-nav padding compensates for the thicker active outline without shifting
# the label or reducing its available width: TEAL/GRAPHITE keep 15px inset
# (2px border + 13px padding), STEEL AQUA keeps 9px (2px + 7px).
# Единая стилизация правой панели настроек. Она всегда наследует выбранную тему.
THEME_TEAL += """
#SettingsTabs::pane { background: rgba(3, 131, 135, 95); border: 1px solid #00E5EA; border-radius: 8px; }
QTabBar::tab { background: rgba(2, 103, 106, 220); color: #FFFFFF; padding: 7px 13px; border: 1px solid rgba(0,242,254,70); border-radius: 5px; margin-right: 3px; font-weight: bold; }
QTabBar::tab:selected { background: rgba(1, 78, 80, 245); border: 2px solid #00F2FE; }
QTabBar::tab:hover { background: rgba(0, 229, 234, 100); }
#SettingsPage { background: rgba(3, 131, 135, 35); border-radius: 8px; }
QGroupBox { color: #FFFFFF; background: rgba(2, 103, 106, 100); border: 1px solid rgba(0,242,254,105); border-radius: 8px; margin-top: 10px; padding-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QComboBox, QLineEdit, QSlider { background: rgba(17,24,39,175); color: #FFFFFF; border: 1px solid rgba(0,242,254,90); border-radius: 5px; padding: 5px; }
QCheckBox { color: #FFFFFF; spacing: 6px; }
QPushButton { color: #FFFFFF; }
#SettingsTitle { color: #FFFFFF; font-size: 20px; font-weight: bold; }
#SettingsInfo { color: #E5FFFF; font-size: 14px; padding: 20px; background: rgba(2,103,106,100); border: 1px solid rgba(0,242,254,80); border-radius: 8px; }
#NavBtn[navSelected="true"] { background-color: #014E50; border: 2px solid #00F2FE; padding: 10px 13px; color: #FFFFFF; }
"""

THEME_GRAPHITE += """
#SettingsTabs::pane { background: rgba(44,44,46,190); border: 1px solid #0A84FF; border-radius: 8px; }
QTabBar::tab { background: rgba(58,58,60,225); color: #F2F2F7; padding: 7px 13px; border: 1px solid rgba(255,255,255,35); border-radius: 5px; margin-right: 3px; font-weight: bold; }
QTabBar::tab:selected { background: rgba(0,102,204,230); border: 2px solid #0A84FF; color: #FFFFFF; }
QTabBar::tab:hover { background: rgba(10,132,255,120); }
#SettingsPage { background: rgba(44,44,46,100); border-radius: 8px; }
QGroupBox { color: #F2F2F7; background: rgba(58,58,60,115); border: 1px solid rgba(10,132,255,100); border-radius: 8px; margin-top: 10px; padding-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QComboBox, QLineEdit { background: rgba(28,28,30,210); color: #F2F2F7; border: 1px solid rgba(10,132,255,95); border-radius: 5px; padding: 5px; }
QCheckBox { color: #F2F2F7; spacing: 6px; }
#SettingsTitle { color: #F2F2F7; font-size: 20px; font-weight: bold; }
#SettingsInfo { color: #F2F2F7; font-size: 14px; padding: 20px; background: rgba(58,58,60,150); border: 1px solid rgba(10,132,255,80); border-radius: 8px; }
#NavBtn[navSelected="true"] { background-color: #0066CC; border: 2px solid #0A84FF; padding: 10px 13px; color: #FFFFFF; }
"""

THEME_STEEL_AQUA += """
#SettingsTabs::pane { background: rgba(42,58,78,205); border: 1px solid #56C4DC; border-radius: 8px; }
QTabBar::tab { background: rgba(24,34,48,235); color: #E1EBF5; padding: 7px 13px; border: 1px solid rgba(86,196,220,80); border-radius: 5px; margin-right: 3px; font-weight: bold; }
QTabBar::tab:selected { background: rgba(39,77,96,245); border: 2px solid #56C4DC; color: #FFFFFF; }
QTabBar::tab:hover { background: rgba(48,66,88,245); }
#SettingsPage { background: rgba(42,58,78,100); border-radius: 8px; }
QGroupBox { color: #E1EBF5; background: rgba(24,34,48,150); border: 1px solid rgba(86,196,220,110); border-radius: 8px; margin-top: 10px; padding-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
QComboBox, QLineEdit { background: rgba(14,23,34,225); color: #E1EBF5; border: 1px solid rgba(86,196,220,95); border-radius: 5px; padding: 5px; }
QCheckBox { color: #E1EBF5; spacing: 6px; }
#SettingsTitle { color: #E1EBF5; font-size: 20px; font-weight: bold; }
#SettingsInfo { color: #E1EBF5; font-size: 14px; padding: 20px; background: rgba(24,34,48,165); border: 1px solid rgba(86,196,220,85); border-radius: 8px; }
#NavBtn[navSelected="true"] { background-color: #274D60; border: 2px solid #56C4DC; padding: 5px 7px; color: #FFFFFF; }
"""


# Убираем стандартный белый фон Qt из правой панели и выпадающих списков.
THEME_TEAL += """
QScrollArea, QScrollArea > QWidget, QScrollArea QWidget#qt_scrollarea_viewport { background: transparent; border: none; }
QComboBox QAbstractItemView { background: #111827; color: #FFFFFF; selection-background-color: #014E50; selection-color: #FFFFFF; }
"""
THEME_GRAPHITE += """
QScrollArea, QScrollArea > QWidget, QScrollArea QWidget#qt_scrollarea_viewport { background: transparent; border: none; }
QComboBox QAbstractItemView { background: #1C1C1E; color: #F2F2F7; selection-background-color: #0066CC; selection-color: #FFFFFF; }
"""
THEME_STEEL_AQUA += """
QScrollArea, QScrollArea > QWidget, QScrollArea QWidget#qt_scrollarea_viewport { background: transparent; border: none; }
QComboBox QAbstractItemView { background: #0E1722; color: #E1EBF5; selection-background-color: #274D60; selection-color: #FFFFFF; }
"""

# FINAL SETTINGS READABILITY PATCH (V4 checkpoint -> text clarity)
THEME_TEAL += r"""
#SettingsPage, #SettingsPage QWidget { color: #FFFFFF; }
#SettingsPage QFormLayout QLabel, #SettingsPage QLabel { color: #FFFFFF; background: transparent; }
#SettingsPage QGroupBox { color: #FFFFFF; background: rgba(2,70,73,150); }
#SettingsPage QComboBox, #SettingsPage QLineEdit { color: #FFFFFF; background: #111827; }
#SettingsPage QComboBox::drop-down { border: none; width: 22px; }
#SettingsPage QCheckBox { color: #FFFFFF; }
#SettingsPage QPushButton { color: #FFFFFF; }
#SettingsPage QScrollArea { background: transparent; }
"""
THEME_GRAPHITE += r"""
#SettingsPage, #SettingsPage QWidget { color: #F2F2F7; }
#SettingsPage QFormLayout QLabel, #SettingsPage QLabel { color: #F2F2F7; background: transparent; }
#SettingsPage QGroupBox { color: #F2F2F7; background: rgba(58,58,60,170); }
#SettingsPage QComboBox, #SettingsPage QLineEdit { color: #F2F2F7; background: #1C1C1E; }
#SettingsPage QComboBox::drop-down { border: none; width: 22px; }
#SettingsPage QCheckBox { color: #F2F2F7; }
#SettingsPage QPushButton { color: #F2F2F7; }
#SettingsPage QScrollArea { background: transparent; }
"""
THEME_STEEL_AQUA += r"""
#SettingsPage, #SettingsPage QWidget { color: #E1EBF5; }
#SettingsPage QFormLayout QLabel, #SettingsPage QLabel { color: #E1EBF5; background: transparent; }
#SettingsPage QGroupBox { color: #E1EBF5; background: rgba(24,34,48,180); }
#SettingsPage QComboBox, #SettingsPage QLineEdit { color: #E1EBF5; background: #1A2433; }
#SettingsPage QComboBox::drop-down { border: none; width: 22px; }
#SettingsPage QCheckBox { color: #E1EBF5; }
#SettingsPage QPushButton { color: #E1EBF5; }
#SettingsPage QScrollArea { background: transparent; }
"""


# Крупная типографика для панелей Видео и Звук.
# Scoped по objectName, чтобы не затрагивать игровой GUI, renderer или keycaps.
_SETTINGS_MEDIA_TYPO = """
#VideoSettingsPage QLabel, #AudioSettingsPage QLabel {
    font-size: 15px;
    font-weight: bold;
}
#VideoSettingsPage QGroupBox, #AudioSettingsPage QGroupBox {
    font-size: 17px;
    font-weight: bold;
}
#VideoSettingsPage QComboBox, #AudioSettingsPage QComboBox {
    font-size: 14px;
    font-weight: bold;
    min-height: 18px;
}
#VideoSettingsPage QCheckBox, #AudioSettingsPage QCheckBox {
    font-size: 13px;
    font-weight: bold;
    min-height: 30px;
}
#AudioSettingsPage QSlider {
    min-height: 24px;
}
"""

THEME_TEAL += _SETTINGS_MEDIA_TYPO
THEME_GRAPHITE += _SETTINGS_MEDIA_TYPO
THEME_STEEL_AQUA += _SETTINGS_MEDIA_TYPO


# ===== V1.6 VISUAL POLISH =====
# Preserve the Retro Legacy layout while bringing the pages to one clean visual
# language: border-first surfaces, restrained hover/focus, and consistent spacing.
# No renderer/game-surface rules are changed here.
THEME_TEAL += r"""
#SettingsTabs::pane { background: transparent; }
#SettingsPage { background: transparent; }
#SettingsPage QGroupBox { background: transparent; }
#SettingsPage #SettingsInfo { background: transparent; }
#SettingsTabs QTabBar::tab:hover,
#SettingsTabs QTabBar::tab:focus { background: rgba(0,229,234,95); border-color: #00F2FE; }
#SettingsPage QPushButton:hover,
#SettingsPage QPushButton:focus { border: 2px solid #00F2FE; background: rgba(1,91,94,210); }
#SettingsPage QComboBox:hover,
#SettingsPage QLineEdit:hover { border-color: #00F2FE; }
#SettingsPage QComboBox:focus,
#SettingsPage QLineEdit:focus { border: 2px solid #00F2FE; }
#ControllerGroup { background: transparent; }
"""
THEME_GRAPHITE += r"""
#SettingsTabs::pane { background: transparent; }
#SettingsPage { background: transparent; }
#SettingsPage QGroupBox { background: transparent; }
#SettingsPage #SettingsInfo { background: transparent; }
#SettingsTabs QTabBar::tab:hover,
#SettingsTabs QTabBar::tab:focus { background: rgba(10,132,255,95); border-color: #0A84FF; }
#SettingsPage QPushButton:hover,
#SettingsPage QPushButton:focus { border: 2px solid #0A84FF; background: rgba(55,55,58,210); }
#SettingsPage QComboBox:hover,
#SettingsPage QLineEdit:hover { border-color: #0A84FF; }
#SettingsPage QComboBox:focus,
#SettingsPage QLineEdit:focus { border: 2px solid #0A84FF; }
#ControllerGroup { background: transparent; }
"""
THEME_STEEL_AQUA += r"""
#SettingsTabs::pane { background: transparent; }
#SettingsPage { background: transparent; }
#SettingsPage QGroupBox { background: transparent; }
#SettingsPage #SettingsInfo { background: transparent; }
#SettingsTabs QTabBar::tab:hover,
#SettingsTabs QTabBar::tab:focus { background: rgba(86,196,220,95); border-color: #56C4DC; }
#SettingsPage QPushButton:hover,
#SettingsPage QPushButton:focus { border: 2px solid #56C4DC; background: rgba(48,66,88,210); }
#SettingsPage QComboBox:hover,
#SettingsPage QLineEdit:hover { border-color: #56C4DC; }
#SettingsPage QComboBox:focus,
#SettingsPage QLineEdit:focus { border: 2px solid #56C4DC; }
#ControllerGroup { background: transparent; }
"""


_SETTINGS_UNIFIED_TYPO = r"""
#SettingsPage,
#SettingsPage QLabel,
#SettingsPage QCheckBox,
#SettingsPage QComboBox,
#SettingsPage QLineEdit,
#SettingsPage QPushButton {
    font-family: "Segoe UI";
    font-size: 12px;
}
#SettingsPage QGroupBox { font-family: "Segoe UI"; font-size: 14px; font-weight: 700; }
#SettingsPage QGroupBox::title { font-family: "Segoe UI"; font-size: 17px; font-weight: 700; }
#SettingsPage QLabel#ControlHeader { font-family: "Segoe UI"; font-size: 11px; font-weight: 700; letter-spacing: 0px; }
#SettingsPage QLabel#ControlAction { font-family: "Segoe UI"; font-size: 11px; font-weight: 700; }
#SettingsPage QLineEdit#KeyCap,
#SettingsPage QLineEdit#ControllerCap { font-family: "Segoe UI"; font-size: 11px; }
#SettingsPage QPushButton#RemapButton { font-family: "Segoe UI"; font-size: 11px; }
#SettingsPage QScrollArea { border: none; }
#SettingsPage QScrollArea > QWidget > QWidget { min-width: 0px; }
"""
THEME_TEAL += _SETTINGS_UNIFIED_TYPO
THEME_GRAPHITE += _SETTINGS_UNIFIED_TYPO
THEME_STEEL_AQUA += _SETTINGS_UNIFIED_TYPO



# Dedicated BlackBoxEmu styling for the dynamically-created Libretro tools.
# These dialogs are independent top-level windows, so they receive their own
# theme QSS instead of relying on the main window's stylesheet inheritance.
_LIBRETRO_TOOLS_PALETTES = {
    "TEAL": {
        "window": "#111827", "titlebar": "#111827", "surface": "#1F2937", "field": "#0B3037",
        "border": "#038387", "accent": "#00F2FE", "button": "#02676A",
        "hover": "#014E50", "pressed": "#02565A", "selected": "#014E50",
        "foreground": "#FFFFFF", "muted": "#A8CBD0", "disabled": "#6F8589",
    },
    "GRAPHITE": {
        "window": "#1C1C1E", "titlebar": "#2C2C2E", "surface": "#2C2C2E", "field": "#232A34",
        "border": "#3A3A3C", "accent": "#0A84FF", "button": "#3A3A3C",
        "hover": "#45454A", "pressed": "#202024", "selected": "#234B70",
        "foreground": "#F2F2F7", "muted": "#AAB7C7", "disabled": "#737B86",
    },
    "STEEL_AQUA": {
        "window": "#1A2433", "titlebar": "#1A2433", "surface": "#2A3A4E", "field": "#203542",
        "border": "#2A3A4E", "accent": "#56C4DC", "button": "#182230",
        "hover": "#3B4D66", "pressed": "#13202C", "selected": "#29485A",
        "foreground": "#E1EBF5", "muted": "#B1BFCF", "disabled": "#718497",
    },
}


def build_libretro_tools_dialog_stylesheet(theme_name="TEAL"):
    """Return the selected BlackBoxEmu theme for both Libretro tool dialogs."""
    theme = str(theme_name or "TEAL").upper()
    palette = _LIBRETRO_TOOLS_PALETTES.get(theme, _LIBRETRO_TOOLS_PALETTES["TEAL"])
    roots = ("QDialog#LibretroInputDevicesDialog", "QDialog#CheatManagerDialog")
    window = ",\n".join(roots)

    def under(*selectors):
        return ",\n".join(f"{root} {selector}" for root in roots for selector in selectors)

    return f"""
{window} {{
    background: transparent;
    color: {palette['foreground']};
    border: none;
}}
{under("QFrame#LibretroToolsSurface")} {{
    background-color: {palette['window']};
    color: {palette['foreground']};
    border: none;
    border-radius: 10px;
}}
{under("QFrame#LibretroToolsTitleBar")} {{
    background-color: {palette['titlebar']};
    border: none;
    border-top-left-radius: 9px;
    border-top-right-radius: 9px;
}}
{under("QLabel#LibretroToolsTitle")} {{
    color: {palette['foreground']};
    background: transparent;
    font-family: "Segoe UI";
    font-size: 12px;
    font-weight: 700;
}}
{under("QPushButton#LibretroToolsClose")} {{
    background: transparent;
    color: {palette['foreground']};
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 0;
    min-height: 24px;
    font-family: "Segoe UI";
    font-size: 19px;
    font-weight: 600;
}}
{under("QPushButton#LibretroToolsClose:hover")} {{
    background: {palette['hover']};
    color: #FFFFFF;
    border-color: {palette['border']};
}}
{under("QWidget#LibretroToolsContent")} {{
    background: transparent;
    color: {palette['foreground']};
}}
{under("QLabel")} {{
    color: {palette['foreground']};
    background: transparent;
}}
{under("QLabel#GameMenuTitle")} {{
    color: {palette['foreground']};
    font-size: 15px;
    font-weight: bold;
    padding-bottom: 6px;
}}
{under("QLabel#LibretroToolsInfo")} {{
    color: {palette['muted']};
    background: transparent;
    font-family: "Segoe UI";
    font-size: 11px;
    font-weight: 400;
    padding: 0;
}}
{under("QLineEdit", "QComboBox", "QListWidget")} {{
    background-color: {palette['field']};
    color: {palette['foreground']};
    border: 1px solid {palette['border']};
    border-radius: 6px;
    padding: 6px;
    selection-background-color: {palette['accent']};
    selection-color: #FFFFFF;
}}
{under("QComboBox:hover", "QLineEdit:hover", "QListWidget:hover")} {{
    border-color: {palette['border']};
}}
{under("QComboBox:focus", "QLineEdit:focus", "QListWidget:focus")} {{
    outline: none;
    border-color: {palette['border']};
}}
{under("QComboBox::drop-down")} {{
    border: none;
    width: 24px;
}}
{under("QComboBox QAbstractItemView")} {{
    background-color: {palette['surface']};
    color: {palette['foreground']};
    border: 1px solid {palette['border']};
    selection-background-color: {palette['selected']};
    selection-color: {palette['foreground']};
    outline: 0;
}}
{under("QScrollArea")} {{
    background-color: {palette['surface']};
    border: 1px solid {palette['border']};
    border-radius: 6px;
}}
{under("QScrollArea QWidget#LibretroInputDevicesBody", "QScrollArea QWidget#qt_scrollarea_viewport")} {{
    background-color: {palette['surface']};
    border: none;
}}
{under("QListWidget::item")} {{
    padding: 5px;
    border-radius: 4px;
}}
{under("QListWidget::item:selected")} {{
    background-color: {palette['selected']};
    color: {palette['foreground']};
}}
{under("QPushButton")} {{
    background-color: {palette['button']};
    color: {palette['foreground']};
    border: 1px solid {palette['border']};
    border-radius: 5px;
    padding: 2px 8px;
    min-height: 21px;
    max-height: 24px;
    font-size: 11px;
    font-weight: 600;
    outline: none;
}}
{under("QPushButton:hover")} {{
    background-color: {palette['hover']};
    border: 1px solid {palette['border']};
    color: #FFFFFF;
}}
{under("QPushButton:focus")} {{
    outline: none;
    border: 1px solid {palette['border']};
}}
{under("QAbstractButton:focus")} {{
    outline: none;
}}
{under("QPushButton:pressed")} {{
    background-color: {palette['pressed']};
    border: 1px solid {palette['border']};
}}
{under("QPushButton:disabled")} {{
    color: {palette['disabled']};
    background-color: {palette['window']};
    border-color: {palette['border']};
}}
{under("QDialogButtonBox")} {{
    background: transparent;
    border: none;
}}
{under("QCheckBox")} {{
    color: {palette['foreground']};
    spacing: 7px;
    background: transparent;
}}
{under("QCheckBox::indicator")} {{
    width: 14px;
    height: 14px;
    border: 1px solid {palette['border']};
    border-radius: 3px;
    background: {palette['field']};
}}
{under("QCheckBox::indicator:checked")} {{
    background: {palette['accent']};
    border: 1px solid {palette['accent']};
}}
{under("QScrollBar:vertical")} {{
    background: {palette['window']};
    width: 8px;
    margin: 2px;
    border: none;
}}
{under("QScrollBar::handle:vertical")} {{
    background: {palette['border']};
    min-height: 24px;
    border-radius: 4px;
}}
{under("QScrollBar::add-line:vertical", "QScrollBar::sub-line:vertical")} {{
    height: 0px;
    border: none;
}}
{under("QScrollBar::add-page:vertical", "QScrollBar::sub-page:vertical")} {{
    background: transparent;
}}
"""
