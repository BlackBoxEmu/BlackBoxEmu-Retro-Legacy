"""Public stylesheet facade.

Keep importing stylesheet constants from ``gui.styles`` for compatibility.
The CSS text itself is split by UI responsibility into small modules so each
area can be maintained independently without changing selectors or cascade
order within that area's stylesheet.
"""
from gui.style_themes import (
    THEME_TEAL, THEME_GRAPHITE, THEME_STEEL_AQUA,
    _SETTINGS_MEDIA_TYPO, _SETTINGS_UNIFIED_TYPO,
)
from gui.style_settings import (
    SETTINGS_QSS, SETTINGS_SHARED_QSS, GAMEPAD_SELECTION_QSS,
    SETTINGS_CHROME_QSS, SETTINGS_PAGE_QSS, SETTINGS_QSS_ROUTING_COUNTS,
    SETTINGS_QSS_UNOWNED_SELECTORS, stabilize_gamepad_selection_qss,
    SYSTEM_PATHS_FOLDOUT_QSS, MGBA_SYSTEM_FOLDOUT_QSS, MGBA_VIDEO_FOLDOUT_QSS,
    CORE_SETTINGS_FOLDOUT_QSS, CORE_SETTINGS_CARD_QSS, BSNES_COMPACT_SLIDERS_QSS,
)
from gui.style_saves import (
    SAVES_SLOTS_QSS, SAVES_SLOTS_THEME_QSS, SAVES_SLOTS_SCROLL_QSS,
    SAVES_SLOTS_SCROLL_THEME_QSS, SAVE_PAGE_ACTION_PALETTE_QSS, BLACKBOX_SAVES_QSS,
)
from gui.style_library import LIBRARY_QSS
from gui.style_game_menu import GAME_MENU_WINDOWED_QSS
