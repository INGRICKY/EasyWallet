from pathlib import Path

from django.conf import settings
from django.template.loader import get_template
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


class VisualShellTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = Path(settings.BASE_DIR)
        cls.header = (root / "templates/partials/_header.html").read_text(encoding="utf-8")
        cls.sidebar_templates = [
            (root / path).read_text(encoding="utf-8")
            for path in (
                "templates/partials/_sidebars.html",
                "templates/admins/_sidebars.html",
                "templates/agent/_sidebars.html",
            )
        ]
        cls.base_templates = [
            (root / path).read_text(encoding="utf-8")
            for path in (
                "templates/base.html",
                "templates/admins/base.html",
                "templates/agent/base.html",
                "templates/transactions/base.html",
            )
        ]
        cls.layout_js = (root / "config/static/assets/js/app-layout.js").read_text(
            encoding="utf-8"
        )
        cls.professional_css = (
            root / "config/static/assets/css/professional-ui.css"
        ).read_text(encoding="utf-8")

    def test_header_exposes_accessible_controls_and_full_brand_identity(self):
        self.assertTrue(
            'data-app-drawer-toggle' in self.header or 'data-sidebar-toggle' in self.header
        )
        self.assertIn('aria-label=', self.header)
        self.assertIn('class="app-brand', self.header)

    def test_all_role_sidebars_are_labelled_navigation_regions(self):
        for sidebar in self.sidebar_templates:
            with self.subTest(sidebar=sidebar[:80]):
                self.assertIn('class="page-sidebar app-sidebar', sidebar)
                self.assertIn('id="main-menu-wrapper"', sidebar)

    def test_all_shells_have_an_accessible_drawer_backdrop(self):
        for base in self.base_templates:
            with self.subTest(base=base[:80]):
                self.assertIn('class="sidebar-backdrop"', base)
                self.assertIn('assets/js/app-layout.js', base)

    def test_drawer_controller_closes_predictably_and_restores_focus(self):
        for contract in (
            "function initAppDrawer()",
            'querySelectorAll("[data-app-drawer-toggle], [data-sidebar-toggle]")',
            'querySelector("[data-app-drawer-backdrop], .sidebar-backdrop")',
            'event.key === "Escape"',
            'setAttribute("aria-expanded"',
            'body.classList.remove("mobile-sidebar-open")',
            "drawerOpener.focus()",
        ):
            with self.subTest(contract=contract):
                self.assertIn(contract, self.layout_js)

    def test_drawer_remains_compatible_with_legacy_shell_markup(self):
        self.assertIn('[data-app-drawer-toggle], [data-sidebar-toggle]', self.layout_js)
        self.assertIn('[data-app-drawer-backdrop], .sidebar-backdrop', self.layout_js)
        self.assertIn("mobileMedia.matches", self.layout_js)
        self.assertIn('body.classList.contains("mobile-sidebar-open")', self.layout_js)
        self.assertIn("drawerOpener = null", self.layout_js)

    def test_long_identity_text_has_visual_truncation_without_losing_content(self):
        self.assertIn(".app-truncate", self.professional_css)
        self.assertIn("text-overflow:ellipsis", self.professional_css)


class VisualFormTests(SimpleTestCase):
    form_templates = (
        "templates/agent/deposit.html",
        "templates/agent/withdrawal.html",
        "templates/user-account/transfer.html",
        "templates/user-account/withdrawal_request.html",
        "templates/admins/create_client.html",
        "templates/admins/create_employee.html",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = Path(settings.BASE_DIR)
        cls.templates = {
            path: (root / path).read_text(encoding="utf-8") for path in cls.form_templates
        }

    def test_representative_forms_use_shared_form_contract(self):
        for path, source in self.templates.items():
            with self.subTest(path=path):
                self.assertIn("app-form", source)

    def test_financial_forms_keep_post_contract_and_accessible_feedback(self):
        expected = {
            "templates/agent/deposit.html": ("method=\"POST\"", "aria-live=\"polite\""),
            "templates/agent/withdrawal.html": ("method=\"POST\"", "role=\"alert\""),
            "templates/user-account/transfer.html": ("method=\"POST\"", "role=\"alert\""),
            "templates/user-account/withdrawal_request.html": (
                "method=\"post\"",
                "role=\"alert\"",
            ),
        }
        for path, contracts in expected.items():
            with self.subTest(path=path):
                for contract in contracts:
                    self.assertIn(contract, self.templates[path])

    def test_management_forms_expose_consistent_action_regions(self):
        for path in (
            "templates/admins/create_client.html",
            "templates/admins/create_employee.html",
        ):
            with self.subTest(path=path):
                self.assertIn("app-actions", self.templates[path])

    def test_deposit_amount_error_is_bound_to_its_field(self):
        source = self.templates["templates/agent/deposit.html"]
        self.assertIn('aria-describedby="amount-error"', source)
        self.assertIn(':aria-invalid="errors.amount', source)
        self.assertIn('id="amount-error"', source)
        self.assertIn("errors.amount", source)


class VisualDataViewTests(SimpleTestCase):
    page_templates = (
        "templates/user-account/index.html",
        "templates/user-account/transactions.html",
        "templates/user-account/saving_plans.html",
        "templates/user-account/subscriptions.html",
        "templates/agent/agent_space.html",
        "templates/agent/transactions.html",
        "templates/admins/admin_space.html",
        "templates/admins/list_user.html",
        "templates/admins/list_agent.html",
        "templates/admins/list_transaction.html",
        "templates/admins/report_list.html",
        "templates/admins/payroll_center.html",
        "templates/admins/manage_plans.html",
    )
    table_templates = (
        "templates/user-account/transactions.html",
        "templates/user-account/saving_plans.html",
        "templates/agent/transactions.html",
        "templates/admins/list_user.html",
        "templates/admins/list_agent.html",
        "templates/admins/list_transaction.html",
        "templates/admins/report_list.html",
        "templates/admins/payroll_center.html",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = Path(settings.BASE_DIR)
        cls.templates = {
            path: (root / path).read_text(encoding="utf-8") for path in cls.page_templates
        }

    def test_every_operational_view_uses_the_shared_page_shell(self):
        for path, source in self.templates.items():
            with self.subTest(path=path):
                self.assertIn("app-page-shell", source)

    def test_every_dense_table_has_a_scroll_container_and_empty_state(self):
        for path in self.table_templates:
            with self.subTest(path=path):
                self.assertIn("app-table-wrap", self.templates[path])
                self.assertIn("app-empty-state", self.templates[path])

    def test_transaction_tables_keep_full_values_and_accessible_names(self):
        for path in (
            "templates/user-account/transactions.html",
            "templates/agent/transactions.html",
            "templates/admins/list_transaction.html",
        ):
            with self.subTest(path=path):
                self.assertRegex(
                    self.templates[path],
                    r'<div class="app-table-wrap"[^>]*tabindex="0"[^>]*role="region"[^>]*aria-label=',
                )
                self.assertRegex(self.templates[path], r'<table[^>]*aria-label=')
                self.assertNotIn("word-break: break-all", self.templates[path])


class VisualCoverageTests(SimpleTestCase):
    representative_templates = (
        "home/home.html",
        "home/documents.html",
        "account/login.html",
        "account/password_reset.html",
        "errors/error_page.html",
        "saving_plans/passbook.html",
        "saving_plans/print_history.html",
        "admins/transaction_print.html",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        root = Path(settings.BASE_DIR)
        cls.sources = {
            name: (root / "templates" / name).read_text(encoding="utf-8")
            for name in cls.representative_templates
        }
        cls.account_base = (root / "templates/account/base.html").read_text(
            encoding="utf-8"
        )

    def test_representative_templates_compile(self):
        for name in self.representative_templates:
            with self.subTest(name=name):
                self.assertIsNotNone(get_template(name))

    def test_public_account_and_error_pages_have_main_landmarks(self):
        self.assertIn('<main class="splash-page"', self.sources["home/home.html"])
        self.assertNotIn('<main class="body', self.account_base)
        self.assertIn("<main", self.sources["account/login.html"])
        self.assertIn("app-page-shell", self.sources["errors/error_page.html"])
        self.assertIn('role="alert"', self.sources["errors/error_page.html"])
        self.assertNotIn('style="', self.sources["errors/error_page.html"])

    def test_secondary_and_print_pages_use_the_shared_shell_contract(self):
        self.assertIn("app-page-shell", self.sources["home/documents.html"])
        self.assertIn("print-area", self.sources["saving_plans/passbook.html"])
        self.assertIn("no-print", self.sources["saving_plans/passbook.html"])
        self.assertIn("app-page-shell", self.sources["saving_plans/print_history.html"])
        self.assertNotIn("app-topbar", self.sources["admins/transaction_print.html"])

    def test_shared_visual_stylesheet_is_loaded_by_every_base(self):
        root = Path(settings.BASE_DIR)
        for path in (
            "templates/base.html",
            "templates/admins/base.html",
            "templates/agent/base.html",
            "templates/transactions/base.html",
            "templates/account/base.html",
            "templates/home/base.html",
        ):
            with self.subTest(path=path):
                source = (root / path).read_text(encoding="utf-8")
                self.assertIn("assets/css/professional-ui.css", source)

    def test_empty_table_states_keep_native_cell_layout(self):
        root = Path(settings.BASE_DIR)
        for path in VisualDataViewTests.table_templates:
            source = (root / path).read_text(encoding="utf-8")
            with self.subTest(path=path):
                self.assertNotRegex(source, r'<td[^>]*class="[^"]*app-empty-state')
