import os
import re
from collections import OrderedDict
from dataclasses import dataclass


# BlackBoxEmu V1.0.8 shader policy: OpenGL fragment shaders only.
# Do not advertise or scan unrelated DirectX/Cg/Slang preset formats.
SUPPORTED_SHADER_EXTENSIONS = {".glsl", ".frag"}

# Stable presentation order for the bundled shader pack. User-added compatible
# GLSL/FRAG files remain supported and are placed after the bundled set.
BUNDLED_SHADER_ORDER = [
    "Aperture Grille",
    "CRT Arcade", "CRT Curved", "CRT Phosphor", "CRT Scanlines", "CRT Soft",
    "HD CRT", "HD Sharp", "LCD Clean", "Retro Color", "Sharp Pixel",
    "xBRZ freescale", "xBRZ+Black & White CRT Curved", "xBRZ_CRT_Trinitron",
    "SABR", "ScaleHQ",
    "NNEDI3", "NEDI", "FSR HD", "Deblur",
    "CRT Royale", "Black_White", "Black_White_CRT", "Black_White_CRT_Curved", "Black_White_HD",
]

PARAMETER_LABELS_RU = {
    "Brightness": "Яркость",
    "Scanlines": "Сканлайны",
    "Vignette": "Затемнение по краям",
    "Curvature": "Изгиб экрана",
    "Phosphor Mask": "Маска люминофора",
    "Softness": "Мягкость",
    "Bloom": "Свечение",
    "Sharpness": "Резкость",
    "Contrast": "Контраст",
    "Saturation": "Насыщенность",
    "Color": "Цвет",
    "Edge Strength": "Сила обработки краёв",
    "Anti-Ringing": "Подавление ореолов",
    "Strength": "Сила эффекта",
    "Detail": "Детализация",
    "Edge Weight": "Вес границ",
    "Threshold": "Порог",
    "Edge Threshold": "Порог обработки краёв",
    "Radius": "Радиус",
    "Edge Protect": "Защита краёв",
}


@dataclass(frozen=True)
class ShaderItem:
    path: str
    display_name: str
    extension: str


@dataclass(frozen=True)
class ShaderParameter:
    name: str
    label: str
    default: float
    minimum: float
    maximum: float
    step: float
    uniform_type: str = "float"


class ShaderManager:
    """Discover and validate BlackBoxEmu-compatible GLSL fragment shaders.

    The real OpenGL compile/link remains in EmulatorOpenGLWidget. This class
    performs a conservative, renderer-specific contract check before a file
    ever reaches the runtime shader pipeline. A bad/foreign shader is therefore
    skipped instead of being allowed to become the active renderer.
    """

    # GLSL directives are case-sensitive; PARAM_TOKEN_RE is intentionally
    # broader only for detecting malformed/unsupported pragma spellings.
    PARAM_RE = re.compile(
        r'^\s*(?://\s*)?#\s*pragma\s+parameter\s+'
        r'([A-Za-z_][A-Za-z0-9_]*)\s+'
        r'"([^"]+)"\s+'
        r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s+'
        r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s+'
        r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s+'
        r'([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*$',
        re.MULTILINE,
    )
    UNIFORM_RE = re.compile(
        r'\buniform\s+(float|int|bool)\s+([A-Za-z_][A-Za-z0-9_]*)\s*;',
        re.MULTILINE,
    )
    TEXTURE_RE = re.compile(r'\buniform\s+sampler2D\s+u_texture\s*;', re.MULTILINE)
    MAIN_RE = re.compile(r'\bvoid\s+main\s*\(', re.MULTILINE)
    FRAGCOLOR_RE = re.compile(r'\bgl_FragColor\b', re.MULTILINE)
    PARAM_TOKEN_RE = re.compile(r'#\s*pragma\s+parameter\b', re.IGNORECASE)

    # Keep the source limit generous enough for user shaders while preventing
    # a malformed multi-gigabyte file from becoming a UI/runtime problem.
    MAX_SOURCE_BYTES = 1024 * 1024

    # Small bounded caches keep shader switching/scanning off the filesystem
    # hot path without retaining user-edited sources forever. Cache keys include
    # the exact file timestamp+size, so a real edit invalidates the entry.
    _SOURCE_CACHE_MAX_ITEMS = 32
    _SOURCE_CACHE_MAX_BYTES = 256 * 1024
    _DESCRIBE_CACHE_MAX_ITEMS = 64

    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.default_dir = os.path.join(base_dir, "shaders")
        # OrderedDict lets successful reads refresh recency so frequently used
        # shaders survive bounded-cache pressure better than one-off scans.
        self._source_cache = OrderedDict()
        self._describe_cache = OrderedDict()

    def invalidate_caches(self):
        """Drop source/metadata caches before an explicit shader re-scan/reload."""
        self._source_cache.clear()
        self._describe_cache.clear()

    @staticmethod
    def _file_signature(path):
        try:
            stat = os.stat(path)
        except OSError:
            return None
        return (
            os.path.normcase(os.path.abspath(path)),
            int(getattr(stat, "st_mtime_ns", int(stat.st_mtime * 1_000_000_000))),
            int(stat.st_size),
        )

    @staticmethod
    def _bounded_cache_get(cache, key):
        value = cache.get(key)
        if value is not None:
            cache.move_to_end(key)
        return value

    @staticmethod
    def _bounded_cache_put(cache, key, value, max_items):
        cache[key] = value
        cache.move_to_end(key)
        while len(cache) > max_items:
            cache.popitem(last=False)

    def ensure_directory(self, directory=None):
        path = directory or self.default_dir
        os.makedirs(path, exist_ok=True)
        return path

    @staticmethod
    def _strip_comments(source):
        """Remove GLSL comments without treating // inside quoted paths as comments.

        Preserve line breaks so diagnostics and multiline regular expressions keep
        their source positions. GLSL itself has no general string expressions, but
        shader preprocessors commonly accept quoted #include paths.
        """
        text = str(source or "")
        output = []
        index = 0
        quote = None
        escaped = False
        length = len(text)

        while index < length:
            char = text[index]
            next_char = text[index + 1] if index + 1 < length else ""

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

            if char in ("\"", "'"):
                quote = char
                output.append(char)
                index += 1
                continue

            if char == "/" and next_char == "/":
                output.append(" ")
                index += 2
                while index < length and text[index] not in "\r\n":
                    index += 1
                continue

            if char == "/" and next_char == "*":
                output.append(" ")
                index += 2
                while index < length:
                    if text[index] == "*" and index + 1 < length and text[index + 1] == "/":
                        index += 2
                        break
                    if text[index] in "\r\n":
                        output.append(text[index])
                    index += 1
                continue

            output.append(char)
            index += 1

        return "".join(output)

    @classmethod
    def _validation_failure(cls, reason, reason_ru=None):
        return {
            "supported": False,
            "executable": False,
            "reason": str(reason),
            "reason_ru": str(reason_ru or reason),
        }

    @classmethod
    def validate_source(cls, path, source):
        """Return a renderer-contract validation result without touching GL."""
        ext = os.path.splitext(str(path))[1].lower()
        if ext not in SUPPORTED_SHADER_EXTENSIONS:
            return cls._validation_failure(
                "unsupported file extension",
                "неподдерживаемое расширение файла",
            )
        if not isinstance(source, str) or not source.strip():
            return cls._validation_failure(
                "shader source is empty or unreadable",
                "shader-файл пустой или не читается",
            )

        code = cls._strip_comments(source)
        if not cls.MAIN_RE.search(code):
            return cls._validation_failure(
                "missing void main()",
                "отсутствует void main()",
            )
        if not cls.TEXTURE_RE.search(code):
            return cls._validation_failure(
                "missing required uniform u_texture",
                "отсутствует обязательный uniform u_texture",
            )
        if not cls.FRAGCOLOR_RE.search(code):
            return cls._validation_failure(
                "missing legacy gl_FragColor output required by the current pipeline",
                "отсутствует gl_FragColor, необходимый текущему pipeline",
            )

        uniforms = {name: uniform_type for uniform_type, name in cls.UNIFORM_RE.findall(code)}
        parameter_matches = list(cls.PARAM_RE.finditer(source))
        parameter_tokens = cls.PARAM_TOKEN_RE.findall(source)

        # A parameter contract must be explicit. Silently accepting a broken
        # pragma would make the UI look functional while the uniform is absent.
        parsed_parameter_count = 0
        seen_parameters = set()
        for match in parameter_matches:
            parsed_parameter_count += 1
            name = match.group(1)
            if name in seen_parameters:
                return cls._validation_failure(
                    f"duplicate #pragma parameter: {name}",
                    f"повторный #pragma parameter: {name}",
                )
            seen_parameters.add(name)
            if name not in uniforms:
                return cls._validation_failure(
                    f"parameter {name} has no float/int/bool uniform",
                    f"параметр {name} не связан с реальным float/int/bool uniform",
                )

        # If the file contains the pragma keyword but none of the supported
        # metadata lines parsed, treat it as invalid instead of silently
        # dropping a foreign parameter syntax into the settings UI.
        if parameter_tokens and parsed_parameter_count == 0:
            return cls._validation_failure(
                "malformed #pragma parameter metadata",
                "некорректная metadata-строка #pragma parameter",
            )

        return {
            "supported": True,
            "executable": True,
            "reason": "",
            "reason_ru": "",
        }

    def read_source(self, path, max_bytes=None):
        limit = int(max_bytes or self.MAX_SOURCE_BYTES)
        signature = self._file_signature(path)
        if signature is not None:
            cached = self._bounded_cache_get(self._source_cache, signature)
            if cached is not None and len(cached.encode("utf-8")) <= limit:
                return cached, ""
        try:
            with open(path, "rb") as fh:
                raw = fh.read(limit + 1)
            if len(raw) > limit:
                return "", "shader source exceeds size limit"
            text = raw.decode("utf-8", errors="replace")
            if signature is not None and len(raw) <= min(limit, self._SOURCE_CACHE_MAX_BYTES):
                self._bounded_cache_put(
                    self._source_cache, signature, text, self._SOURCE_CACHE_MAX_ITEMS
                )
            return text, ""
        except (OSError, UnicodeError) as exc:
            return "", str(exc)

    def validate_file(self, path):
        ext = os.path.splitext(str(path))[1].lower()
        if ext not in SUPPORTED_SHADER_EXTENSIONS:
            return self._validation_failure(
                "unsupported file extension",
                "неподдерживаемое расширение файла",
            )
        source, read_error = self.read_source(path)
        if read_error:
            return self._validation_failure(
                f"shader file cannot be read: {read_error}",
                f"shader-файл не читается: {read_error}",
            )
        result = self.validate_source(path, source)
        result["extension"] = ext
        return result

    def scan_report(self, directory):
        self.ensure_directory(directory)
        result = []
        rejected = []
        seen = set()
        for root, dirs, files in os.walk(directory):
            dirs[:] = sorted(
                (d for d in dirs if d not in {".git", "__pycache__"}),
                key=str.casefold,
            )
            for name in sorted(files, key=str.casefold):
                ext = os.path.splitext(name)[1].lower()
                if ext not in SUPPORTED_SHADER_EXTENSIONS:
                    continue
                path = os.path.abspath(os.path.join(root, name))
                key = os.path.normcase(path)
                if key in seen:
                    continue
                seen.add(key)
                rel = os.path.relpath(path, directory)
                display = os.path.splitext(rel)[0].replace(os.sep, " / ")
                validation = self.validate_file(path)
                if validation.get("supported", False):
                    result.append(ShaderItem(path=path, display_name=display, extension=ext))
                else:
                    rejected.append({
                        "path": path,
                        "display_name": display,
                        "extension": ext,
                        "reason": validation.get("reason", "unsupported shader"),
                        "reason_ru": validation.get("reason_ru", "неподдерживаемый shader"),
                    })

        rank = {name.casefold(): i for i, name in enumerate(BUNDLED_SHADER_ORDER)}

        def _rank_key(item):
            # display_name uses " / " for nested shader directories; rank
            # against the final segment so user folders do not break matching.
            last_segment = item.display_name.split(" / ")[-1]
            return (rank.get(last_segment.casefold(), 1000), item.display_name.casefold())

        result.sort(key=_rank_key)
        rejected.sort(key=lambda x: x["display_name"].casefold())
        return result, rejected

    def scan(self, directory):
        """Return only shaders that satisfy the BlackBoxEmu static contract."""
        result, _ = self.scan_report(directory)
        return result

    @staticmethod
    def localize_parameter_label(label, language="RU"):
        if str(language).upper() == "RU":
            return PARAMETER_LABELS_RU.get(str(label), str(label))
        return str(label)

    def describe(self, path):
        ext = os.path.splitext(path)[1].lower()
        signature = self._file_signature(path)
        if signature is not None:
            cached = self._bounded_cache_get(self._describe_cache, signature)
            if cached is not None:
                return cached
        source, read_error = self.read_source(path)
        if read_error:
            validation = self._validation_failure(
                f"shader file cannot be read: {read_error}",
                f"shader-файл не читается: {read_error}",
            )
        else:
            validation = self.validate_source(path, source)

        code = self._strip_comments(source or "")
        uniforms = {name: uniform_type for uniform_type, name in self.UNIFORM_RE.findall(code)}
        params = []
        if validation.get("supported", False):
            for match in self.PARAM_RE.finditer(source or ""):
                name, label, default, minimum, maximum, step = match.groups()
                uniform_type = uniforms.get(name)
                if uniform_type is None:
                    continue
                try:
                    p = ShaderParameter(
                        name=name,
                        label=label,
                        default=float(default),
                        minimum=float(minimum),
                        maximum=float(maximum),
                        step=max(1e-6, float(step)),
                        uniform_type=uniform_type,
                    )
                except ValueError:
                    continue
                if p.minimum > p.maximum:
                    p = ShaderParameter(p.name, p.label, p.default, p.maximum, p.minimum, p.step, p.uniform_type)
                default_clamped = min(p.maximum, max(p.minimum, p.default))
                params.append(
                    ShaderParameter(
                        p.name, p.label, default_clamped,
                        p.minimum, p.maximum, p.step, p.uniform_type,
                    )
                )

        result = {
            "kind": "GLSL Fragment" if ext in SUPPORTED_SHADER_EXTENSIONS else ext.lstrip("."),
            "extension": ext,
            "executable": bool(validation.get("supported", False)),
            "supported": bool(validation.get("supported", False)),
            "reason": validation.get("reason", ""),
            "reason_ru": validation.get("reason_ru", ""),
            "parameters": tuple(params),
        }
        if signature is not None:
            self._bounded_cache_put(
                self._describe_cache, signature, result, self._DESCRIBE_CACHE_MAX_ITEMS
            )
        return result

