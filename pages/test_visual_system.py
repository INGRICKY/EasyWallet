from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase


class VisualSystemStaticTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project_root = Path(settings.BASE_DIR)
        cls.professional_css = (
            cls.project_root / "config/static/assets/css/professional-ui.css"
        ).read_text(encoding="utf-8")
        cls.responsive_css = (
            cls.project_root / "config/static/assets/css/responsive.css"
        ).read_text(encoding="utf-8")
        cls.theme_styles = (
            cls.project_root / "templates/partials/_theme_styles.html"
        ).read_text(encoding="utf-8")

    def test_professional_stylesheet_exposes_shared_component_contract(self):
        for selector in (
            ".app-page-header",
            ".app-card",
            ".app-form",
            ".app-table-wrap",
            ".app-status",
            ".app-empty-state",
            ".app-actions",
            ":focus-visible",
        ):
            with self.subTest(selector=selector):
                self.assertIn(selector, self.professional_css)

    def test_responsive_stylesheet_owns_breakpoints_and_reduced_motion(self):
        self.assertRegex(self.responsive_css, r"max-width:\s*991\.98px")
        self.assertRegex(self.responsive_css, r"max-width:\s*640px")
        self.assertIn("prefers-reduced-motion: reduce", self.responsive_css)
        self.assertIn("overflow-x: auto", self.responsive_css)
        self.assertIn("min-height: 40px", self.responsive_css)

    def test_theme_keeps_original_fixed_dark_palette_defaults(self):
        for color in (
            "#d8a933",
            "#11120f",
            "#f8fafc",
            "#e5e7eb",
            "#a7adba",
            "#070806",
        ):
            with self.subTest(color=color):
                self.assertIn(color, self.theme_styles)

        self.assertNotIn("branding.primary_color", self.theme_styles)
        self.assertNotIn("enterprise.primary_color", self.theme_styles)

    def test_theme_partial_does_not_own_static_responsive_breakpoints(self):
        active_theme_styles = self.theme_styles.split("{% comment %}")[0] + self.theme_styles.rsplit(
            "{% endcomment %}", 1
        )[-1]
        self.assertNotIn("@media (max-width", active_theme_styles)
        self.assertNotIn("@media(max-width", active_theme_styles)
