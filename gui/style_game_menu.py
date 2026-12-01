"""Windowed in-game menu QSS additions."""

# Compact pause-menu metrics are used only in ordinary windowed mode.
# The existing per-theme GameMenu rules remain authoritative for colours,
# selected-item borders, and fullscreen styling.
GAME_MENU_WINDOWED_QSS = r"""
QFrame#GameMenu[compactWindowed="true"] {
    border-radius: 11px;
}
QFrame#GameMenu[compactWindowed="true"] QLabel#GameMenuTitle {
    font-size: 14px;
    padding-bottom: 5px;
}
QFrame#GameMenu[compactWindowed="true"] QPushButton {
    min-height: 31px;
    padding: 4px 8px;
    font-size: 11px;
    border-radius: 6px;
}
"""
