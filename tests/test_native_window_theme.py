import unittest

from the_manga_reader.native_window_theme import (
    _colorref,
    _interpolate_palette,
    get_titlebar_palette,
)


class NativeTitlebarPaletteTests(unittest.TestCase):
    def test_light_palette_has_light_caption_and_dark_text(self):
        palette = get_titlebar_palette("light")
        self.assertEqual(palette["caption"], (237, 240, 245))
        self.assertEqual(palette["text"], (32, 39, 53))

    def test_dark_and_oled_palettes_are_distinct(self):
        self.assertEqual(get_titlebar_palette("dark")["caption"], (23, 26, 33))
        self.assertEqual(get_titlebar_palette("oled")["caption"], (0, 0, 0))

    def test_unknown_theme_falls_back_to_dark(self):
        self.assertEqual(get_titlebar_palette("unknown"), get_titlebar_palette("dark"))

    def test_colorref_uses_windows_rgb_byte_order(self):
        self.assertEqual(_colorref((0x12, 0x34, 0x56)), 0x563412)

    def test_interpolation_reaches_both_endpoints(self):
        start, end = get_titlebar_palette("light"), get_titlebar_palette("dark")
        self.assertEqual(_interpolate_palette(start, end, 0.0), start)
        self.assertEqual(_interpolate_palette(start, end, 1.0), end)

    def test_interpolation_midpoint_is_between_palettes(self):
        start, end = get_titlebar_palette("light"), get_titlebar_palette("dark")
        middle = _interpolate_palette(start, end, 0.5)
        for key in ("caption", "text", "border"):
            for a, b, value in zip(start[key], end[key], middle[key]):
                self.assertGreaterEqual(value, min(a, b))
                self.assertLessEqual(value, max(a, b))

    def test_interpolation_clamps_progress(self):
        start, end = get_titlebar_palette("light"), get_titlebar_palette("dark")
        self.assertEqual(_interpolate_palette(start, end, -1), start)
        self.assertEqual(_interpolate_palette(start, end, 2), end)


if __name__ == "__main__":
    unittest.main()
