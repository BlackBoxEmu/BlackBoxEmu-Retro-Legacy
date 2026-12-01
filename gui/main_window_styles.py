"""MainWindow theme/style coordination, separated from window/runtime logic."""

import re
import time
from gui.styles import (
    THEME_TEAL, THEME_GRAPHITE, THEME_STEEL_AQUA, GAME_MENU_WINDOWED_QSS,
    SETTINGS_CHROME_QSS, BLACKBOX_SAVES_QSS, LIBRARY_QSS,
    SETTINGS_SHARED_QSS, GAMEPAD_SELECTION_QSS, CORE_SETTINGS_CARD_QSS,
    SETTINGS_PAGE_QSS, SYSTEM_PATHS_FOLDOUT_QSS, stabilize_gamepad_selection_qss,
)

# One frame at 60 FPS is ~16.7 ms. Runtime theme switches must stay cheap enough
# not to pause the emulator's GUI-thread render timer.
STYLE_APPLY_BUDGET_MS = 16.7

def _tag_theme_selectors(qss, theme):
    """Make each theme selector conditional without changing unrelated widgets."""
    tagged = []
    for selector_group, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", qss, re.S):
        selectors = []
        for selector in selector_group.split(","):
            selector = selector.strip()
            if not selector:
                continue
            # The game surface can be a QOpenGLWidget. Do not make its style
            # depend on the runtime theme property: even a targeted repolish of
            # that widget can disturb its active render path. Its stable black
            # presentation is supplied once by _make_static_root_stylesheet().
            if re.search(r"#ScreenLabel\b", selector):
                continue
            if 'bbTheme=' not in selector:
                # Most legacy rules are ID-scoped. Tag their principal target;
                # generic rules are scoped beneath the themed central widget.
                target = re.search(r"#([A-Za-z_][A-Za-z0-9_]*)", selector)
                if target:
                    token = target.group(0)
                    selector = selector[:target.start()] + token + f'[bbTheme="{theme}"]' + selector[target.end():]
                else:
                    selector = f'QWidget[bbTheme="{theme}"] {selector}'
            selectors.append(selector)
        if selectors:
            tagged.append(",\n".join(selectors) + " {" + declarations + "}")
    return "\n".join(tagged)


def _theme_target_names():
    """Return principal ID targets whose unscoped rules we dynamically theme."""
    names = set()
    for theme_css in (THEME_TEAL, THEME_GRAPHITE, THEME_STEEL_AQUA):
        for selector_group, _declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", theme_css, re.S):
            for selector in selector_group.split(","):
                selector = selector.strip()
                if not selector or 'bbTheme=' in selector:
                    continue
                target = re.search(r"#([A-Za-z_][A-Za-z0-9_]*)", selector)
                if target and target.group(1) != "ScreenLabel":
                    names.add(target.group(1))
    return frozenset(names)


_THEME_OBJECT_NAMES = _theme_target_names() | frozenset({"FullscreenStatusOverlay"})
_THEME_SHELL_REFRESH_NAMES = frozenset({
    "CentralWidget", "TitleBar", "TitleLabel", "TitleBtn", "CloseBtn",
    "BodyWidget", "SideBar", "NavBtn", "StatusLabel", "ControlsInfo",
    "VramLabel", "KeyTester", "GameMenu", "GameMenuTitle",
    "FullscreenStatusOverlay",
})
_THEME_SETTINGS_CHROME_NAMES = frozenset({
    "SettingsTabs", "SaveSettingsButton", "ResetSettingsButton", "ReturnToGameButton",
})


def _make_static_root_stylesheet():
    """Install all shell themes once; runtime changes only update bbTheme properties."""
    theme_qss = "\n".join((
        _tag_theme_selectors(THEME_TEAL, "TEAL"),
        _tag_theme_selectors(THEME_GRAPHITE, "GRAPHITE"),
        _tag_theme_selectors(THEME_STEEL_AQUA, "STEEL_AQUA"),
    ))
    # Keep the emulation surface visually neutral across themes and completely
    # out of the runtime dynamic-property/repolish path. It can be an active
    # QOpenGLWidget while the player switches themes from the sidebar.
    stable_video_surface_qss = "\n#ScreenLabel { background-color: #000000; border: none; border-radius: 6px; }\n"
    return theme_qss + stable_video_surface_qss + GAME_MENU_WINDOWED_QSS + SETTINGS_SHARED_QSS + GAMEPAD_SELECTION_QSS


_STATIC_ROOT_STYLESHEET = _make_static_root_stylesheet()

_THEME_CSS_VARIANTS = (
    ("TEAL", THEME_TEAL),
    ("GRAPHITE", THEME_GRAPHITE),
    ("STEEL_AQUA", THEME_STEEL_AQUA),
)
_SETTINGS_PAGE_META = {
    1: ("video", "VideoSettingsPage"),
    2: ("audio", "AudioSettingsPage"),
    3: ("controls", "SettingsPage"),
    4: ("systems", "SystemsSettingsPage"),
}
_SETTINGS_GENERIC_THEME_SELECTOR = re.compile(
    r"^(?:QGroupBox|QComboBox|QLineEdit|QSlider|QCheckBox|QPushButton|QScrollArea|QWidget)(?:\b|\s|:|\[|$)"
)
_THEME_REFRESH_WIDGET_CLASSES = frozenset({
    # QWidget is intentionally excluded: broad QWidget selectors are inherited
    # from the page root and should not cause a full descendant repolish.
    "QAbstractItemView", "QCheckBox", "QComboBox", "QFrame", "QGroupBox",
    "QLabel", "QLineEdit", "QListWidget", "QPushButton", "QRadioButton",
    "QScrollArea", "QScrollBar", "QSlider", "QTabBar",
})


def _stylesheet_refresh_spec(qss, page_object_name):
    """Return the named controls and concrete widget classes themed by a page QSS."""
    object_names = set()
    widget_classes = set()
    for selector_group, _declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", str(qss or ""), re.S):
        for selector in selector_group.split(","):
            selector = selector.strip()
            if not selector:
                continue
            object_names.update(re.findall(r"#([A-Za-z_][A-Za-z0-9_]*)", selector))
            widget_classes.update(
                name for name in re.findall(r"\b(Q[A-Z][A-Za-z0-9_]*)\b", selector)
                if name in _THEME_REFRESH_WIDGET_CLASSES
            )
    object_names.discard(page_object_name)
    return frozenset(object_names), frozenset(widget_classes)


def _scope_theme_ancestors(qss, page_object_name):
    """Scope shell-ancestor theme selectors to a standalone page root.

    Only rewrite a theme property when it is the leading ancestor selector.
    Replacing every occurrence corrupts selectors such as
    ``QScrollArea QWidget#qt_scrollarea_viewport[bbTheme=...]``.
    """
    page_prefix = f"#{page_object_name}"
    blocks = []
    for selector_group, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", str(qss or ""), re.S):
        scoped = []
        for selector in selector_group.split(","):
            selector = selector.strip()
            if not selector:
                continue
            rewritten = selector
            for theme_name, _theme_css in _THEME_CSS_VARIANTS:
                ancestor = f'QWidget[bbTheme="{theme_name}"]'
                if not rewritten.startswith(ancestor):
                    continue
                remainder = rewritten[len(ancestor):].lstrip()
                if remainder.startswith(page_prefix):
                    remainder = remainder[len(page_prefix):]
                    rewritten = f'{page_prefix}[bbTheme="{theme_name}"]{remainder}'
                else:
                    rewritten = f'{page_prefix}[bbTheme="{theme_name}"] {remainder}'
                break
            scoped.append(rewritten)
        if scoped:
            blocks.append(",\n".join(scoped) + " {" + declarations + "}")
    return "\n".join(blocks)


def _settings_theme_rules_for_page(theme_css, page_ids):
    """Keep only shared theme rules that can style this Settings page."""
    blocks = []
    for selector_group, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", theme_css, re.S):
        kept = []
        for selector in selector_group.split(","):
            selector = selector.strip()
            if not selector or re.search(r"#(?:ScreenLabel|CentralWidget|TitleBar|TitleLabel|TitleBtn|CloseBtn|BodyWidget|SideBar|NavBtn|StatusLabel|ControlsInfo|VramLabel|KeyTester|GameMenu)\b", selector):
                continue
            ids = set(re.findall(r"#([A-Za-z_][A-Za-z0-9_]*)", selector))
            if ids:
                if ids.intersection(page_ids):
                    kept.append(selector)
            elif _SETTINGS_GENERIC_THEME_SELECTOR.match(selector):
                kept.append(selector)
        if kept:
            blocks.append(",\n".join(kept) + " {" + declarations + "}")
    return "\n".join(blocks)


def build_settings_page_stylesheet(tab_index, theme_name=None):
    """Build a Settings page sheet for one palette or all palettes.

    Runtime theme switching passes ``theme_name`` and receives a palette-specific
    sheet. That mirrors V1.1.6: only the visible page is repolished, never every
    hidden page and every descendant in the application.
    """
    try:
        tab_index = int(tab_index)
    except (TypeError, ValueError):
        return ""
    meta = _SETTINGS_PAGE_META.get(tab_index)
    if meta is None:
        return ""
    page_key, page_object_name = meta
    page_qss = SETTINGS_PAGE_QSS.get(page_key, "")
    if not page_qss:
        return ""
    page_ids = set(re.findall(r"#([A-Za-z_][A-Za-z0-9_]*)", page_qss))
    page_ids.add(page_object_name)

    if theme_name is not None:
        theme_name = str(theme_name or "TEAL").upper()
        theme_css = dict(_THEME_CSS_VARIANTS).get(theme_name, THEME_TEAL)
        stable_qss = stabilize_gamepad_selection_qss(
            theme_css + GAMEPAD_SELECTION_QSS + page_qss
        )
    else:
        theme_variants = []
        for palette_name, theme_css in _THEME_CSS_VARIANTS:
            relevant = _settings_theme_rules_for_page(theme_css, page_ids)
            tagged = _tag_theme_selectors(relevant, palette_name)
            theme_variants.append(_scope_theme_ancestors(tagged, page_object_name))
        scoped_gamepad = _scope_theme_ancestors(GAMEPAD_SELECTION_QSS, page_object_name)
        scoped_page = _scope_theme_ancestors(page_qss, page_object_name)
        stable_qss = stabilize_gamepad_selection_qss(
            "\n".join(theme_variants + [scoped_gamepad, scoped_page])
        )
    # The overlay supplies the unchanged 2px bright cursor. Keep the actual
    # controls' border metrics at their normal baseline so row heights remain
    # constant as gamepadSelected changes. Sliders have no outer border at rest.
    stable_qss += f"""
/* Geometry lock for gamepad selection: all visual emphasis is painted by the overlay. */
#{page_object_name} QPushButton[gamepadSelected=\"true\"],
#{page_object_name} QComboBox[gamepadSelected=\"true\"],
#{page_object_name} QLineEdit[gamepadSelected=\"true\"] {{ border-width: 1px; border-style: solid; }}
#{page_object_name} QSlider[gamepadSelected=\"true\"] {{ border-width: 0px; border-style: none; }}
"""
    return stable_qss


def build_settings_page_static_stylesheet(tab_index):
    """Build the page's stable structural QSS, leaving palette rules to root QSS."""
    try:
        tab_index = int(tab_index)
    except (TypeError, ValueError):
        return ""
    meta = _SETTINGS_PAGE_META.get(tab_index)
    if meta is None:
        return ""
    page_key, _page_object_name = meta
    page_qss = SETTINGS_PAGE_QSS.get(page_key, "")
    if not page_qss:
        return ""
    return stabilize_gamepad_selection_qss(GAMEPAD_SELECTION_QSS + page_qss)


# Library and Save Slots used to build a new page-local sheet after each theme
# switch. Library in particular may contain hundreds of rows. Their page QSS
# already contains all three theme variants, so it is safe to install it once.
_STATIC_LIBRARY_PAGE_QSS = _scope_theme_ancestors(
    GAMEPAD_SELECTION_QSS + LIBRARY_QSS, "LibraryPage"
)
_STATIC_SAVES_PAGE_QSS = _scope_theme_ancestors(
    GAMEPAD_SELECTION_QSS + SETTINGS_SHARED_QSS + BLACKBOX_SAVES_QSS, "SavesPage"
)
_LIBRARY_THEME_REFRESH_SPEC = _stylesheet_refresh_spec(_STATIC_LIBRARY_PAGE_QSS, "LibraryPage")
_SAVES_THEME_REFRESH_SPEC = _stylesheet_refresh_spec(_STATIC_SAVES_PAGE_QSS, "SavesPage")
_PATHS_CONTENT_THEME_REFRESH_SPEC = _stylesheet_refresh_spec(SETTINGS_PAGE_QSS.get("paths", ""), "PathsSettingsSectionContent")
_PATHS_SECTION_THEME_REFRESH_SPEC = _stylesheet_refresh_spec(SYSTEM_PATHS_FOLDOUT_QSS, "PathsSettingsSection")
_SETTINGS_THEME_REFRESH_SPECS = {
    index: _stylesheet_refresh_spec(build_settings_page_stylesheet(index), page_name)
    for index, (_key, page_name) in _SETTINGS_PAGE_META.items()
}


class MainWindowStylesMixin:
    """Own style-sheet application while MainWindow remains a compatible facade."""

    def _current_theme_stylesheet(self):
        """Return the canonical shell stylesheet for the current theme."""
        if self.current_theme == "TEAL":
            return THEME_TEAL
        if self.current_theme == "GRAPHITE":
            return THEME_GRAPHITE
        return THEME_STEEL_AQUA

    def _apply_root_theme_styles(self, theme_css=None):
        """Install root QSS once; repolish only the shell during live switches."""
        central = self.centralWidget()
        if central is None:
            return
        if getattr(self, "_theme_property_targets_root", None) is not central:
            candidates = [central]
            candidates.extend(central.findChildren(type(central)))
            menu_targets = []
            for menu_root in (getattr(self, "game_menu", None), getattr(self, "disk_control_frame", None)):
                if menu_root is not None:
                    candidates.append(menu_root)
                    children = menu_root.findChildren(type(central))
                    candidates.extend(children)
                    menu_targets.extend(children)
            targets, seen = [], set()
            for widget in candidates:
                if widget is None or id(widget) in seen:
                    continue
                seen.add(id(widget))
                try:
                    if widget.objectName() in _THEME_OBJECT_NAMES:
                        targets.append(widget)
                except RuntimeError:
                    continue
            self._theme_property_targets_root = central
            self._theme_property_targets = tuple(targets)
            self._theme_menu_refresh_targets = tuple(menu_targets)

        self._refresh_dynamic_game_menu_theme()

        pages = getattr(self, "pages", None)
        visible_page = pages.currentIndex() if pages is not None else 0
        refresh_targets = []
        for widget in getattr(self, "_theme_property_targets", ()):
            try:
                name = widget.objectName()
                if widget.property("bbTheme") != self.current_theme:
                    widget.setProperty("bbTheme", self.current_theme)
                # The V1.1.6 contract: repolish shell widgets immediately. Settings
                # chrome, About controls and all large page trees have dedicated
                # visible-page refreshes below; they are not duplicated here.
                if name in _THEME_SHELL_REFRESH_NAMES:
                    refresh_targets.append(widget)
            except RuntimeError:
                continue

        if visible_page == 3:
            panel = getattr(self, "settings_panel", None)
            tabs = getattr(panel, "tabs", None) if panel is not None else None
            if tabs is not None:
                try:
                    tab_bar = tabs.tabBar()
                    if tab_bar.property("bbTheme") != self.current_theme:
                        tab_bar.setProperty("bbTheme", self.current_theme)
                except (RuntimeError, AttributeError):
                    pass

        if visible_page == 4:
            for name in ("about_licenses_button", "about_legal_button", "about_system_info_button"):
                button = getattr(self, name, None)
                if button is not None:
                    try:
                        if button.property("bbTheme") != self.current_theme:
                            button.setProperty("bbTheme", self.current_theme)
                    except RuntimeError:
                        continue

        if not getattr(self, "_static_root_stylesheet_installed", False):
            self.setStyleSheet(_STATIC_ROOT_STYLESHEET)
            self._static_root_stylesheet_installed = True
            self._settings_chrome_last_theme = str(self.current_theme)
            self._last_root_theme_applied = str(self.current_theme)
            return

        if getattr(self, "_last_root_theme_applied", None) == str(self.current_theme):
            return
        refresh_targets.extend(getattr(self, "_theme_menu_refresh_targets", ()))
        self._repolish_cached_widgets(refresh_targets)
        self._last_root_theme_applied = str(self.current_theme)

    def _refresh_dynamic_game_menu_theme(self):
        """Refresh the late-created Disk Control overlay without scanning app pages."""
        frame = getattr(self, "disk_control_frame", None)
        if frame is None:
            return
        theme = str(getattr(self, "current_theme", "TEAL") or "TEAL")
        try:
            # Import lazily so the stylesheet coordinator remains importable by
            # source-only diagnostics that do not install the GUI dependencies.
            from PyQt5.QtWidgets import QWidget
            widgets = (frame, *frame.findChildren(QWidget))
        except (ImportError, RuntimeError):
            return
        refresh = []
        for widget in widgets:
            try:
                if widget.objectName() not in {"GameMenu", "GameMenuTitle", "GameMenuStatus"}:
                    continue
                if widget.property("bbTheme") != theme:
                    widget.setProperty("bbTheme", theme)
                    refresh.append(widget)
            except RuntimeError:
                continue
        if refresh:
            # Re-polish the overlay and its small control set because the frame's
            # theme selector also controls descendant QPushButton rules.
            self._repolish_cached_widgets(widgets)

    def _repolish_cached_widgets(self, widgets):
        seen = set()
        for widget in widgets:
            if widget is None or id(widget) in seen:
                continue
            seen.add(id(widget))
            try:
                style = widget.style()
                style.unpolish(widget)
                style.polish(widget)
                widget.update()
            except (RuntimeError, AttributeError):
                continue

    def _cached_page_theme_refresh_targets(self, key, page, spec):
        """Build the QSS-owned repolish list once for this exact page instance."""
        if page is None:
            return ()
        cache = getattr(self, "_page_theme_refresh_target_cache", None)
        if cache is None:
            cache = {}
            self._page_theme_refresh_target_cache = cache
        entry = cache.get(key)
        if entry is not None and entry[0] is page:
            return entry[1]
        targets = self._build_page_theme_refresh_targets(page, spec)
        cache[key] = (page, targets)
        return targets

    def _apply_cached_theme_page_styles(self, page, key, stylesheet, spec):
        """Install an all-palettes page sheet once, then repolish only its targets.

        The sheet contains TEAL/GRAPHITE/STEEL_AQUA selectors. Updating bbTheme
        properties is therefore sufficient for a live theme change; no full-page
        setStyleSheet() pass is needed after the first installation.
        """
        if page is None:
            return False
        theme = str(getattr(self, "current_theme", "TEAL"))
        targets = self._cached_page_theme_refresh_targets(key, page, spec)
        object_names, _widget_classes = spec
        properties_changed = False
        for widget in targets:
            try:
                if widget is not page and widget.objectName() not in object_names:
                    continue
                if widget.property("bbTheme") != theme:
                    widget.setProperty("bbTheme", theme)
                    properties_changed = True
            except RuntimeError:
                continue

        stylesheet_changed = page.styleSheet() != stylesheet
        if stylesheet_changed:
            # Setting QSS initially polishes the page subtree with the selected
            # bbTheme values already in place.
            page.setStyleSheet(stylesheet)
        elif properties_changed:
            # On later theme changes only QSS-owning widgets are refreshed.
            self._repolish_cached_widgets(targets)
        return stylesheet_changed

    def _refresh_page_palette(self, page, key, spec):
        """Synchronously repolish only the visible page's palette-dependent controls."""
        self._repolish_cached_widgets(self._cached_page_theme_refresh_targets(key, page, spec))

    def _build_page_theme_refresh_targets(self, page, spec):
        """Cache only controls selected by page QSS; skip the whole QWidget tree."""
        if page is None:
            return ()
        object_names, widget_classes = spec
        targets = [page]
        find_children = getattr(page, "findChildren", None)
        children = find_children(type(page)) if callable(find_children) else ()
        for widget in children:
            try:
                if widget.objectName() in object_names:
                    targets.append(widget)
                    continue
                inherits = getattr(widget, "inherits", None)
                if callable(inherits) and any(inherits(class_name) for class_name in widget_classes):
                    targets.append(widget)
            except RuntimeError:
                continue
        return tuple(targets)

    def _prime_theme_refresh_targets(self):
        """Cache only compact Settings chrome targets; large pages stay lazy."""
        if getattr(self, "_settings_chrome_refresh_targets", None) is not None:
            return
        central = self.centralWidget()
        if central is None:
            return
        panel = getattr(self, "settings_panel", None)
        tabs = getattr(panel, "tabs", None) if panel is not None else None
        targets = []
        for widget in [central] + central.findChildren(type(central)):
            try:
                name = widget.objectName()
                is_tab_bar = bool(
                    tabs is not None and widget.inherits("QTabBar")
                    and (widget.parent() is tabs or widget.parentWidget() is tabs)
                )
                if name in _THEME_SETTINGS_CHROME_NAMES or is_tab_bar:
                    targets.append(widget)
            except RuntimeError:
                continue
        self._settings_chrome_refresh_targets = tuple(targets)
        self._settings_chrome_last_theme = str(self.current_theme)

    def _refresh_page_theme_targets(self):
        """Refresh the one currently visible page, never hidden page trees."""
        pages = getattr(self, "pages", None)
        if pages is None:
            return
        theme_css = self._current_theme_stylesheet()
        active = pages.currentIndex()
        if active == 1:
            self._apply_library_theme_styles(theme_css)
        elif active == 2:
            self._apply_saves_theme_styles(theme_css)
        elif active == 3:
            self._apply_active_settings_styles()
        elif active == 4:
            self._apply_about_widget_styles()

    def _refresh_all_core_settings_themes(self):
        """Compatibility no-op; only the active Settings tab refreshes core cards."""
        return None

    def _apply_settings_chrome_styles(self):
        panel = getattr(self, "settings_panel", None)
        if panel is None:
            return
        # This sheet contains no theme literals, so install it once only.
        chrome_qss = SETTINGS_CHROME_QSS
        if panel.styleSheet() != chrome_qss:
            panel.setStyleSheet(chrome_qss)

    def _apply_active_settings_styles(self, initial=False):
        """Prewarm all Settings pages at startup; refresh only the visible tab later."""
        panel = getattr(self, "settings_panel", None)
        tabs = getattr(panel, "tabs", None) if panel is not None else None
        if tabs is None:
            return
        if initial and not getattr(self, "_ui_ready", False):
            if getattr(self, "_settings_pages_qss_prepared", False):
                return
            for index in range(1, min(tabs.count(), 5)):
                self._apply_settings_tab_styles(index)
            self._settings_pages_qss_prepared = True
            return

        pages = getattr(self, "pages", None)
        if pages is not None and pages.currentIndex() != 3:
            return
        self._repolish_settings_chrome()
        self._apply_settings_tab_styles()

    def _refresh_core_settings_card_theme(self, selector):
        """Refresh the small set of widgets whose QSS depends on bbTheme."""
        card_panel = selector.get("panel") if selector else None
        targets = []
        panel_changed = False
        if card_panel is not None:
            panel_changed = card_panel.property("bbTheme") != self.current_theme
            if panel_changed:
                card_panel.setProperty("bbTheme", self.current_theme)
            qss_changed = card_panel.styleSheet() != CORE_SETTINGS_CARD_QSS
            if qss_changed:
                card_panel.setStyleSheet(CORE_SETTINGS_CARD_QSS)
            if panel_changed or qss_changed:
                targets.extend((card_panel, *selector.get("buttons", {}).values()))
        for surface in selector.get("surfaces", ()) if selector else ():
            if surface is None:
                continue
            if surface.property("bbTheme") != self.current_theme:
                surface.setProperty("bbTheme", self.current_theme)
                targets.append(surface)
            if surface.objectName() == "BsnesAdvancedVideoSection":
                slider_names = {"BsnesLuminanceSlider", "BsnesSaturationSlider"}
                pending = list(surface.children())
                while pending:
                    child = pending.pop()
                    try:
                        child_name = child.objectName()
                    except (AttributeError, RuntimeError):
                        child_name = ""
                    if child_name in slider_names and child.property("bbTheme") != self.current_theme:
                        child.setProperty("bbTheme", self.current_theme)
                        targets.append(child)
                    try:
                        pending.extend(child.children())
                    except (AttributeError, RuntimeError):
                        continue
        seen = set()
        for widget in targets:
            if widget is None or id(widget) in seen:
                continue
            seen.add(id(widget))
            try:
                style = widget.style()
                style.unpolish(widget)
                style.polish(widget)
                widget.update()
            except RuntimeError:
                continue

    def _repolish_settings_chrome(self):
        """Refresh Settings chrome only when the theme changes.

        The target list is built once. Re-scanning the complete MainWindow tree
        on every left-menu click made navigation increasingly expensive as the
        1.1.7 core cards added more controls to the Settings pages.
        """
        theme = str(getattr(self, "current_theme", "TEAL"))
        if getattr(self, "_settings_chrome_last_theme", None) == theme:
            return

        targets = getattr(self, "_settings_chrome_refresh_targets", None)
        if targets is None:
            central = self.centralWidget()
            if central is None:
                return
            panel = getattr(self, "settings_panel", None)
            tabs = getattr(panel, "tabs", None) if panel is not None else None
            collected = []
            for widget in [central] + central.findChildren(type(central)):
                name = widget.objectName()
                is_tab_bar = False
                try:
                    is_tab_bar = widget.inherits("QTabBar") and tabs is not None and (
                        widget.parent() is tabs or widget.parentWidget() is tabs
                    )
                except RuntimeError:
                    pass
                if name in _THEME_SETTINGS_CHROME_NAMES or is_tab_bar:
                    collected.append(widget)
            targets = tuple(collected)
            self._settings_chrome_refresh_targets = targets

        for widget in targets:
            try:
                style = widget.style()
                style.unpolish(widget)
                style.polish(widget)
                widget.update()
            except RuntimeError:
                # A widget may have been deleted during a pending close.
                continue
        self._settings_chrome_last_theme = theme

    def _apply_saves_theme_styles(self, theme_css=None):
        page = getattr(self, "saves_page", None)
        if page is None:
            return
        pages = getattr(self, "pages", None)
        if getattr(self, "_ui_ready", False) and pages is not None and pages.currentIndex() != 2:
            return
        if page.property("bbTheme") != self.current_theme:
            page.setProperty("bbTheme", self.current_theme)
        if theme_css is None:
            theme_css = self._current_theme_stylesheet()
        saves_qss = theme_css + GAMEPAD_SELECTION_QSS + SETTINGS_SHARED_QSS + BLACKBOX_SAVES_QSS
        if page.styleSheet() != saves_qss:
            page.setStyleSheet(saves_qss)


    def _apply_library_theme_styles(self, theme_css=None):
        page = getattr(self, "library_page", None)
        if page is None:
            return
        pages = getattr(self, "pages", None)
        if getattr(self, "_ui_ready", False) and pages is not None and pages.currentIndex() != 1:
            return
        if theme_css is None:
            theme_css = self._current_theme_stylesheet()
        library_qss = theme_css + GAMEPAD_SELECTION_QSS + LIBRARY_QSS
        if page.styleSheet() != library_qss:
            page.setStyleSheet(library_qss)


    def _apply_status_and_about_theme_styles(self):
        if hasattr(self, "status_bar"):
            self.status_bar.set_theme(self.current_theme)
        pages = getattr(self, "pages", None)
        if not getattr(self, "_ui_ready", False) or pages is None or pages.currentIndex() == 4:
            self._apply_about_widget_styles()

    def _apply_styles_impl(self):
        """Use V1.1.6's visible-page theme path; hidden pages stay untouched."""
        profile = bool(getattr(self, "_frame_profile_enabled", False))
        total_started = time.perf_counter() if profile else None
        theme_css = self._current_theme_stylesheet()

        started = time.perf_counter() if profile else None
        self._apply_root_theme_styles(theme_css)
        root_ms = (time.perf_counter() - started) * 1000.0 if profile else 0.0

        started = time.perf_counter() if profile else None
        self._apply_settings_chrome_styles()
        initial = not getattr(self, "_ui_ready", False)
        self._apply_active_settings_styles(initial=initial)
        settings_ms = (time.perf_counter() - started) * 1000.0 if profile else 0.0

        started = time.perf_counter() if profile else None
        self._apply_saves_theme_styles(theme_css)
        saves_ms = (time.perf_counter() - started) * 1000.0 if profile else 0.0

        started = time.perf_counter() if profile else None
        self._apply_library_theme_styles(theme_css)
        library_ms = (time.perf_counter() - started) * 1000.0 if profile else 0.0

        started = time.perf_counter() if profile else None
        self._apply_status_and_about_theme_styles()
        status_ms = (time.perf_counter() - started) * 1000.0 if profile else 0.0

        if profile and total_started is not None:
            pages = getattr(self, "pages", None)
            panel = getattr(self, "settings_panel", None)
            tabs = getattr(panel, "tabs", None) if panel is not None else None
            visible_page = pages.currentIndex() if pages is not None else -1
            active_tab = tabs.currentIndex() if tabs is not None else -1
            total_ms = (time.perf_counter() - total_started) * 1000.0
            print(
                "[UITHEME][PROFILE] "
                f"visible_page={visible_page} settings_tab={active_tab} "
                f"root_ms={root_ms:.2f} settings_ms={settings_ms:.2f} "
                f"saves_ms={saves_ms:.2f} library_ms={library_ms:.2f} "
                f"status_ms={status_ms:.2f} total_ms={total_ms:.2f}"
            )

    def apply_styles(self):
        """Apply styles without globally freezing paints during a live theme switch."""
        initial = not getattr(self, "_ui_ready", False)
        profile_enabled = bool(getattr(self, "_frame_profile_enabled", False))
        style_started = time.perf_counter() if profile_enabled else None
        if initial:
            # A runtime-log fingerprint distinguishes this hot-path fix from
            # earlier V1.1.7/V2 packages that shared the same app version.
            print(
                "[UI][THEME_SWITCH] revision=V116_ACTIVE_PAGE_V4_2026-11-20 "
                "visible_page_only=1 per_theme_qss=1 hidden_page_refresh=deferred"
            )

        # Whole-window update suppression is useful only during construction. In
        # runtime it can stall the emulation surface's paint requests; targeted
        # child updates below are sufficient for a theme-property transition.
        if initial:
            self.setUpdatesEnabled(False)
        try:
            self._apply_styles_impl()
        finally:
            if initial:
                self.setUpdatesEnabled(True)
            if profile_enabled and style_started is not None:
                try:
                    elapsed_ms = (time.perf_counter() - style_started) * 1000.0
                    status = "OVER_BUDGET" if elapsed_ms > STYLE_APPLY_BUDGET_MS else "within_budget"
                    print(
                        f"[UISTYLE] apply_styles_batch elapsed_ms={elapsed_ms:.2f} "
                        f"budget_ms={STYLE_APPLY_BUDGET_MS:.1f} status={status} "
                        f"root_qss_reinstalled={int(initial)} updates_batched={int(initial)}"
                    )
                except Exception:
                    pass

    def _apply_styles_staged(self):
        """Compatibility entry point; theme changes use cached static QSS and targeted updates."""
        self.apply_styles()
