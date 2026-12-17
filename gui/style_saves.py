"""Save/load page QSS, including slot layout and theme variants."""

# Save/Load slots: compact modern BlackBoxEmu / Windows 11-style cards.
# Shared geometry; each shell theme provides its own surface/accent treatment below.
# Windowed mode hides the help legend and uses 28px two-line rows; fullscreen
# keeps the original 25/26px single-line row presentation unchanged.
SAVES_SLOTS_QSS = r"""
#SavesPage[saveLayoutMode="windowed"] #StateSlotButton {
    min-height: 28px;
    max-height: 28px;
    padding: 1px 7px;
    font-size: 11px;
    font-weight: 500;
}
#SavesPage[saveLayoutMode="windowed"] #StateSlotButton:pressed {
    padding-top: 1px;
    padding-left: 7px;
}
#SavesPage[saveLayoutMode="fullscreen"] #StateSlotButton {
    min-height: 25px;
    max-height: 26px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 500;
}
""" + r"""
#SavesPage { background: transparent; }
#SavesPage #StateSlotButton {
    background: rgba(255,255,255,0.045);
    color: #F2F2F7;
    border: 1px solid rgba(255,255,255,0.10);
    border-radius: 8px;
    padding: 2px 8px;
    min-height: 25px;
    max-height: 26px;
    font-size: 11px;
    font-weight: 500;
    text-align: left;
}
#SavesPage #StateSlotButton:hover {
    background: rgba(255,255,255,0.085);
    border-color: rgba(255,255,255,0.18);
}
#SavesPage #StateSlotButton:pressed {
    padding-top: 5px;
    padding-left: 11px;
}
#SavesPage #SaveSelectedStateButton,
#SavesPage #DeleteSelectedStateButton,
#SavesPage #LoadSelectedStateButton,
#SavesPage #ReturnToGameButton {
    min-height: 34px;
    border-radius: 8px;
    padding: 6px 10px;
    font-weight: 600;
}
#SavesPage #StateSlotButton[gamepadSelected="true"] {
    border-width: 2px;
}
#SavesPage #SaveSelectedStateButton[gamepadSelected="true"],
#SavesPage #DeleteSelectedStateButton[gamepadSelected="true"],
#SavesPage #LoadSelectedStateButton[gamepadSelected="true"],
#SavesPage #ReturnToGameButton[gamepadSelected="true"] {
    border-width: 2px;
}
"""

SAVES_SLOTS_THEME_QSS = """
#SavesPage[bbTheme="TEAL"] #StateSlotButton {
    background: rgba(2,103,106,0.34); color: #E5FFFF;
    border: 1px solid rgba(0,242,254,0.16);
}
#SavesPage[bbTheme="TEAL"] #StateSlotButton:hover {
    background: rgba(2,103,106,0.58); border-color: rgba(0,242,254,0.34);
}
#SavesPage[bbTheme="TEAL"] #StateSlotButton:checked,
#SavesPage[bbTheme="TEAL"] #StateSlotButton[gamepadSelected="true"] {
    background: #02676A; color: #FFFFFF; border: 2px solid #00F2FE;
}

#SavesPage[bbTheme="GRAPHITE"] #StateSlotButton {
    background: rgba(58,58,60,0.52); color: #F2F2F7;
    border: 1px solid rgba(255,255,255,0.08);
}
#SavesPage[bbTheme="GRAPHITE"] #StateSlotButton:hover {
    background: rgba(70,70,74,0.82); border-color: rgba(10,132,255,0.30);
}
#SavesPage[bbTheme="GRAPHITE"] #StateSlotButton:checked,
#SavesPage[bbTheme="GRAPHITE"] #StateSlotButton[gamepadSelected="true"] {
    background: #3A3A3C; color: #FFFFFF; border: 2px solid #0A84FF;
}

#SavesPage[bbTheme="STEEL_AQUA"] #StateSlotButton {
    background: rgba(42,58,78,0.58); color: #E1EBF5;
    border: 1px solid rgba(86,196,220,0.15);
}
#SavesPage[bbTheme="STEEL_AQUA"] #StateSlotButton:hover {
    background: rgba(42,58,78,0.84); border-color: rgba(86,196,220,0.34);
}
#SavesPage[bbTheme="STEEL_AQUA"] #StateSlotButton:checked,
#SavesPage[bbTheme="STEEL_AQUA"] #StateSlotButton[gamepadSelected="true"] {
    background: #274D60; color: #FFFFFF; border: 2px solid #56C4DC;
}

#SavesPage[bbTheme="TEAL"] #SaveSelectedStateButton,
#SavesPage[bbTheme="TEAL"] #DeleteSelectedStateButton,
#SavesPage[bbTheme="TEAL"] #LoadSelectedStateButton,
#SavesPage[bbTheme="TEAL"] #ReturnToGameButton {
    background: #02676A; color: #FFFFFF; border: 1px solid #00F2FE; border-radius: 8px;
}
#SavesPage[bbTheme="GRAPHITE"] #SaveSelectedStateButton,
#SavesPage[bbTheme="GRAPHITE"] #DeleteSelectedStateButton,
#SavesPage[bbTheme="GRAPHITE"] #LoadSelectedStateButton,
#SavesPage[bbTheme="GRAPHITE"] #ReturnToGameButton {
    background: #3A3A3C; color: #F2F2F7; border: 1px solid #0A84FF; border-radius: 8px;
}
#SavesPage[bbTheme="STEEL_AQUA"] #SaveSelectedStateButton,
#SavesPage[bbTheme="STEEL_AQUA"] #DeleteSelectedStateButton,
#SavesPage[bbTheme="STEEL_AQUA"] #LoadSelectedStateButton,
#SavesPage[bbTheme="STEEL_AQUA"] #ReturnToGameButton {
    background: #2A3A4E; color: #E1EBF5; border: 1px solid #56C4DC; border-radius: 8px;
}
"""


SAVES_SLOTS_SCROLL_QSS = r"""
#SavesPage #StateSlotsScrollArea { background: transparent; border: none; }
#SavesPage #StateSlotsScrollArea QWidget#StateSlotsContainer { background: transparent; }
#SavesPage #StateSlotsScrollArea QScrollBar:vertical {
    background: transparent; width: 7px; min-width: 7px; max-width: 7px;
    margin: 2px 2px 2px 0; border: none; border-radius: 3px;
}
#SavesPage #StateSlotsScrollArea QScrollBar::handle:vertical {
    min-height: 28px; background: rgba(111,188,192,150); border: none; border-radius: 3px;
}
#SavesPage #StateSlotsScrollArea QScrollBar::handle:vertical:hover { background: #00C8D3; }
#SavesPage #StateSlotsScrollArea QScrollBar::add-line:vertical,
#SavesPage #StateSlotsScrollArea QScrollBar::sub-line:vertical { height: 0; background: transparent; }
#SavesPage #StateSlotsScrollArea QScrollBar::add-page:vertical,
#SavesPage #StateSlotsScrollArea QScrollBar::sub-page:vertical { background: transparent; }
"""

SAVES_SLOTS_SCROLL_THEME_QSS = r"""
#SavesPage[bbTheme="TEAL"] #StateSlotsScrollArea QScrollBar::handle:vertical { background: #075B5E; }
#SavesPage[bbTheme="TEAL"] #StateSlotsScrollArea QScrollBar::handle:vertical:hover { background: #00C8D3; }
#SavesPage[bbTheme="GRAPHITE"] #StateSlotsScrollArea QScrollBar::handle:vertical { background: #3B3B40; }
#SavesPage[bbTheme="GRAPHITE"] #StateSlotsScrollArea QScrollBar::handle:vertical:hover { background: #0A84FF; }
#SavesPage[bbTheme="STEEL_AQUA"] #StateSlotsScrollArea QScrollBar::handle:vertical { background: #244A5A; }
#SavesPage[bbTheme="STEEL_AQUA"] #StateSlotsScrollArea QScrollBar::handle:vertical:hover { background: #56C4DC; }
"""

# Save-page action buttons use the exact same normal palette as the settings
# footer Save/Reset controls; only the save-page layout differs.
SAVE_PAGE_ACTION_PALETTE_QSS = r"""
#SavesPage #SaveSelectedStateButton,
#SavesPage #DeleteSelectedStateButton,
#SavesPage #LoadSelectedStateButton,
#SavesPage #ReturnToGameButton {
    min-height: 21px;
    padding: 3px 10px;
    border-radius: 6px;
    font-size: 10px;
    font-weight: bold;
    color: #FFFFFF;
    background-color: #26313F;
    border: 1px solid #6FBCC0;
}

#SavesPage[bbTheme="TEAL"] #SaveSelectedStateButton,
#SavesPage[bbTheme="TEAL"] #DeleteSelectedStateButton,
#SavesPage[bbTheme="TEAL"] #LoadSelectedStateButton,
#SavesPage[bbTheme="TEAL"] #ReturnToGameButton {
    background-color: rgba(2, 103, 106, 220);
    color: #FFFFFF;
    border: 1px solid rgba(0, 242, 254, 70);
}
#SavesPage[bbTheme="TEAL"] #SaveSelectedStateButton:hover,
#SavesPage[bbTheme="TEAL"] #DeleteSelectedStateButton:hover,
#SavesPage[bbTheme="TEAL"] #LoadSelectedStateButton:hover,
#SavesPage[bbTheme="TEAL"] #ReturnToGameButton:hover,
#SavesPage[bbTheme="TEAL"] #SaveSelectedStateButton:pressed,
#SavesPage[bbTheme="TEAL"] #DeleteSelectedStateButton:pressed,
#SavesPage[bbTheme="TEAL"] #LoadSelectedStateButton:pressed,
#SavesPage[bbTheme="TEAL"] #ReturnToGameButton:pressed,
#SavesPage[bbTheme="TEAL"] #SaveSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="TEAL"] #DeleteSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="TEAL"] #LoadSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="TEAL"] #ReturnToGameButton[gamepadSelected="true"] {
    background-color: rgba(1, 78, 80, 245);
    color: #FFFFFF;
    border: 2px solid #00F2FE;
}

#SavesPage[bbTheme="GRAPHITE"] #SaveSelectedStateButton,
#SavesPage[bbTheme="GRAPHITE"] #DeleteSelectedStateButton,
#SavesPage[bbTheme="GRAPHITE"] #LoadSelectedStateButton,
#SavesPage[bbTheme="GRAPHITE"] #ReturnToGameButton {
    background-color: rgba(58, 58, 60, 225);
    color: #FFFFFF;
    border: 1px solid rgba(255, 255, 255, 35);
}
#SavesPage[bbTheme="GRAPHITE"] #SaveSelectedStateButton:hover,
#SavesPage[bbTheme="GRAPHITE"] #DeleteSelectedStateButton:hover,
#SavesPage[bbTheme="GRAPHITE"] #LoadSelectedStateButton:hover,
#SavesPage[bbTheme="GRAPHITE"] #ReturnToGameButton:hover,
#SavesPage[bbTheme="GRAPHITE"] #SaveSelectedStateButton:pressed,
#SavesPage[bbTheme="GRAPHITE"] #DeleteSelectedStateButton:pressed,
#SavesPage[bbTheme="GRAPHITE"] #LoadSelectedStateButton:pressed,
#SavesPage[bbTheme="GRAPHITE"] #ReturnToGameButton:pressed,
#SavesPage[bbTheme="GRAPHITE"] #SaveSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="GRAPHITE"] #DeleteSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="GRAPHITE"] #LoadSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="GRAPHITE"] #ReturnToGameButton[gamepadSelected="true"] {
    background-color: rgba(0, 102, 204, 230);
    color: #FFFFFF;
    border: 2px solid #0A84FF;
}

#SavesPage[bbTheme="STEEL_AQUA"] #SaveSelectedStateButton,
#SavesPage[bbTheme="STEEL_AQUA"] #DeleteSelectedStateButton,
#SavesPage[bbTheme="STEEL_AQUA"] #LoadSelectedStateButton,
#SavesPage[bbTheme="STEEL_AQUA"] #ReturnToGameButton {
    background-color: rgba(24, 34, 48, 235);
    color: #FFFFFF;
    border: 1px solid rgba(86, 196, 220, 80);
}
#SavesPage[bbTheme="STEEL_AQUA"] #SaveSelectedStateButton:hover,
#SavesPage[bbTheme="STEEL_AQUA"] #DeleteSelectedStateButton:hover,
#SavesPage[bbTheme="STEEL_AQUA"] #LoadSelectedStateButton:hover,
#SavesPage[bbTheme="STEEL_AQUA"] #ReturnToGameButton:hover,
#SavesPage[bbTheme="STEEL_AQUA"] #SaveSelectedStateButton:pressed,
#SavesPage[bbTheme="STEEL_AQUA"] #DeleteSelectedStateButton:pressed,
#SavesPage[bbTheme="STEEL_AQUA"] #LoadSelectedStateButton:pressed,
#SavesPage[bbTheme="STEEL_AQUA"] #ReturnToGameButton:pressed,
#SavesPage[bbTheme="STEEL_AQUA"] #SaveSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="STEEL_AQUA"] #DeleteSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="STEEL_AQUA"] #LoadSelectedStateButton[gamepadSelected="true"],
#SavesPage[bbTheme="STEEL_AQUA"] #ReturnToGameButton[gamepadSelected="true"] {
    background-color: rgba(39, 77, 96, 245);
    color: #FFFFFF;
    border: 2px solid #56C4DC;
}

#SavesPage #SaveSelectedStateButton[gamepadSelected="true"],
#SavesPage #DeleteSelectedStateButton[gamepadSelected="true"],
#SavesPage #LoadSelectedStateButton[gamepadSelected="true"],
#SavesPage #ReturnToGameButton[gamepadSelected="true"] {
    border-width: 2px;
}
"""

# Keep one final stylesheet composition. The action palette is appended last
# intentionally so its compact Save-page button metrics override slot defaults.
BLACKBOX_SAVES_QSS = (
    SAVES_SLOTS_QSS
    + SAVES_SLOTS_THEME_QSS
    + SAVES_SLOTS_SCROLL_QSS
    + SAVES_SLOTS_SCROLL_THEME_QSS
    + SAVE_PAGE_ACTION_PALETTE_QSS
)
