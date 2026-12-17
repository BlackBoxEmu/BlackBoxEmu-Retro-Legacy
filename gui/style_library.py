"""Library page QSS."""

# Library — Windows 11-inspired modern list, scoped only to the Library page.
LIBRARY_QSS = r"""
#LibraryPage { background: transparent; }

/* Library toolbar buttons intentionally mirror the Settings top-tab geometry. */
#LibraryPage #LibraryTabButton {
    min-height: 23px; max-height: 26px;
    padding: 3px 12px;
    margin-right: 4px;
    border-radius: 5px;
    font-size: 12px;
    font-weight: bold;
    background: rgba(2, 70, 73, 220);
    color: #FFFFFF;
    border: 1px solid rgba(0,242,254,55);
}
#LibraryPage #LibraryTabButton:hover {
    background: rgba(0, 229, 234, 100);
    border: 1px solid rgba(0,242,254,140);
}
#LibraryPage #LibraryTabButton:pressed {
    background: rgba(1, 72, 75, 245);
    border: 2px solid #00F2FE;
}
#LibraryPage #LibraryTabButton[selectedFilter="true"] {
    background: rgba(1, 72, 75, 245); border: 2px solid #00F2FE;
}
#LibraryPage #LibraryTabButton:disabled {
    color: rgba(255,255,255,90);
    background: rgba(30,42,50,150);
    border: 1px solid rgba(0,242,254,35);
}

#LibraryPage #LibraryFoldersList, #LibraryPage #LibraryGamesList {
    background-color: rgba(6,25,34,185); border: 1px solid rgba(111,188,192,85);
    border-radius: 10px; padding: 4px; outline: none; color: #E8FFFF;
}
#LibraryPage #LibraryFoldersList { font-size: 11px; }
#LibraryPage #LibraryGamesList { font-size: 11px; outline: none; }
#LibraryPage #LibraryFoldersList::item { margin: 2px; padding: 8px 10px; border-radius: 7px; }
#LibraryPage #LibraryFoldersList::item:hover { background-color: rgba(0,242,254,30); }
#LibraryPage #LibraryFoldersList::item:selected {
    background-color: rgba(1,78,80,245); border: 2px solid #00F2FE; color: #FFFFFF;
}
/* Game rows are rounded cards painted by LibraryGameDelegate, not by the native item style. */
#LibraryPage #LibraryGamesList::item { background: transparent; border: none; margin: 0px; padding: 0px; outline: none; }
#LibraryPage #LibraryGamesList::item:selected { background: transparent; border: none; }
#LibraryPage #LibraryGamesList::item:focus { outline: none; border: none; }
#LibraryPage #LibraryCountLabel { color: #D8FFFF; font-size: 11px; font-weight: 600; padding: 6px 10px; }
#LibraryPage #LibraryHintLabel {
    color: #AFC2CA; font-size: 10px; padding: 6px; background-color: rgba(14,35,46,130);
    border-radius: 7px; border: 1px solid rgba(111,188,192,55);
}

/* Library list scrollbars use the same modern scrollbar as Settings. */
#LibraryPage QScrollBar:vertical {
    background: transparent;
    width: 7px;
    min-width: 7px;
    max-width: 7px;
    margin: 2px 4px 2px 0px;
    border: none;
    border-radius: 3px;
    outline: none;
}
#LibraryPage QScrollBar::handle:vertical {
    min-height: 44px;
    background: #075B5E;
    border: none;
    border-radius: 3px;
    margin: 0px;
}
#LibraryPage QScrollBar::handle:vertical:hover { background: #00C8D3; }
#LibraryPage QScrollBar::handle:vertical:pressed { background: #00A8B0; }
#LibraryPage QScrollBar::add-line:vertical,
#LibraryPage QScrollBar::sub-line:vertical,
#LibraryPage QScrollBar::add-page:vertical,
#LibraryPage QScrollBar::sub-page:vertical {
    background: transparent; border: none; height: 0px; width: 0px;
}
#LibraryPage QScrollBar:focus, #LibraryPage QScrollBar::handle:vertical:focus { outline: none; }

QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryTabButton {
    background: rgba(58,58,60,225); border: 1px solid rgba(255,255,255,35); color: #F2F2F7;
}
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryTabButton:hover { background: rgba(10,132,255,120); border: 1px solid #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryTabButton:pressed, QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryTabButton[selectedFilter="true"] { background: rgba(0,102,204,230); border: 2px solid #0A84FF; }
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryTabButton:disabled { background: rgba(35,35,39,165); color: rgba(242,242,247,90); border: 1px solid rgba(255,255,255,30); }
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryFoldersList, QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryGamesList {
    background-color: rgba(24,24,27,220); border: 1px solid rgba(10,132,255,105); color: #F2F2F7;
}
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryFoldersList::item:selected {
    background-color: #3A3A3C; border: 2px solid #0A84FF;
}
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryFoldersList::item:hover { background-color: rgba(10,132,255,30); }
QWidget[bbTheme="GRAPHITE"] #LibraryPage #LibraryCountLabel { color: #D9E8FF; }
QWidget[bbTheme="GRAPHITE"] #LibraryPage QScrollBar::handle:vertical { background: #3B3B40; border: none; }
QWidget[bbTheme="GRAPHITE"] #LibraryPage QScrollBar::handle:vertical:hover { background: #0A84FF; }

QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryTabButton {
    background: #34465B; border: 1px solid #8FB8C4; color: #E1EBF5;
}
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryTabButton:hover { background: #40556C; border: 1px solid #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryTabButton:pressed, QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryTabButton[selectedFilter="true"] { background: #40556C; border: 2px solid #56C4DC; }
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryTabButton:disabled { background: rgba(26,36,51,150); color: rgba(225,235,245,90); border: 1px solid rgba(143,184,196,55); }
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryFoldersList, QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryGamesList {
    background-color: rgba(20,31,43,215); border: 1px solid rgba(86,196,220,100); color: #E1EBF5;
}
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryFoldersList::item:selected {
    background-color: #274D60; border: 2px solid #56C4DC;
}
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage #LibraryCountLabel { color: #DCEAF2; }
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage QScrollBar::handle:vertical { background: #244A5A; border: none; }
QWidget[bbTheme="STEEL_AQUA"] #LibraryPage QScrollBar::handle:vertical:hover { background: #56C4DC; }

# BlackBoxEmu About page
#AboutPage { background: transparent; }
#AboutLogo { background: transparent; border: none; }
QLabel#AboutName { color: #FFFFFF; font-size: 18px; font-weight: 800; padding: 4px 6px; }
QLabel#AboutVersion { color: #9BEFF1; font-size: 12px; padding: 0 6px; }
QLabel#AboutAuthor {
    color: #FFFFFF;
    background: rgba(3,131,135,115);
    border: 1px solid rgba(0,242,254,175);
    border-radius: 8px;
    font-size: 14px;
    font-weight: 800;
    padding: 5px 12px;
    min-width: 150px;
}
QPushButton#AboutActionButton {
    min-height: 28px;
    max-height: 28px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 700;
    border-radius: 6px;
    margin: 0px;
}
QPushButton#AboutActionButton[bbTheme="TEAL"] { background: rgba(2,103,106,190); color: #E5FFFF; border: 1px solid rgba(0,242,254,130); }
QPushButton#AboutActionButton[bbTheme="TEAL"]:hover { background: rgba(1,78,80,225); border: 1px solid #00F2FE; }
QPushButton#AboutActionButton[bbTheme="GRAPHITE"] { background: rgba(58,58,60,205); color: #F2F2F7; border: 1px solid rgba(10,132,255,130); }
QPushButton#AboutActionButton[bbTheme="GRAPHITE"]:hover { background: rgba(0,102,204,220); border: 1px solid #0A84FF; }
QPushButton#AboutActionButton[bbTheme="STEEL_AQUA"] { background: rgba(64,85,108,205); color: #E1EBF5; border: 1px solid rgba(86,196,220,130); }
QPushButton#AboutActionButton[bbTheme="STEEL_AQUA"]:hover { background: rgba(39,77,96,225); border: 1px solid #56C4DC; }
QPushButton#AboutActionButton:pressed { padding-top: 5px; padding-bottom: 3px; }



/* ===== BlackBoxEmu About: final visual overrides ===== */
#AboutPage QLabel#AboutName {
    color: #FFFFFF;
    font-size: 18px;
    font-weight: bold;
    padding: 3px 6px;
}
#AboutPage QLabel#AboutVersion {
    color: #DDFBFF;
    font-size: 12px;
    font-weight: bold;
    padding: 0 6px 3px 6px;
}
#AboutPage QLabel#AboutAuthor {
    color: #FFFFFF;
    background: rgba(3, 131, 135, 205);
    border: 1px solid rgba(0, 242, 254, 230);
    border-radius: 9px;
    font-size: 13px;
    font-weight: bold;
    padding: 6px 14px;
    min-width: 160px;
    max-width: 220px;
}
#AboutPage QPushButton#AboutActionButton {
    background: #02676A;
    color: #FFFFFF;
    border: 1px solid #1BA6AA;
    border-radius: 8px;
    min-height: 21px;
    max-height: 21px;
    padding: 2px 12px;
    font-size: 11px;
    font-weight: bold;
}
#AboutPage QPushButton#AboutActionButton:hover {
    background: #087A7E;
    color: #FFFFFF;
    border: 1px solid #00F2FE;
}
#AboutPage QPushButton#AboutActionButton:pressed {
    background: #014E50;
    color: #FFFFFF;
    border: 1px solid #00DCE5;
    padding-top: 6px;
}
#AboutPage QPushButton#AboutActionButton:disabled {
    background: #22484A;
    color: #8BA9AA;
    border: 1px solid #386466;
}
#AboutPage QLabel#AboutLogo {
    background: transparent;
    border: none;
}
QLabel#AboutCopyright {
    color: #FFFFFF;
    font-size: 11px;
    font-weight: 700;
    line-height: 1.2em;
    padding: 3px 8px 0 8px;
}

"""
