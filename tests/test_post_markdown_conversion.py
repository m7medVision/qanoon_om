from pytest import raises

from qanoon_om.post_markdown_conversion import (
    DEFAULT_MARKDOWN_OPTIONS,
    build_markdown_options,
    convert_post_html_to_markdown,
    sanitize_post_html,
)


class TestBuildMarkdownOptions:
    def test_build_markdown_options_uses_expected_defaults(self):
        options = build_markdown_options()

        assert options == DEFAULT_MARKDOWN_OPTIONS

    def test_build_markdown_options_rejects_strip_and_convert_together(self):
        with raises(ValueError, match="strip and convert"):
            build_markdown_options({"convert": ["p"]})


class TestSanitizePostHTML:
    def test_sanitize_post_html_removes_script_and_style_nodes(self):
        sanitized_html = sanitize_post_html(
            "<p>Intro</p><script>alert(1)</script><style>.x{color:red;}</style><p>Body</p>"
        )

        assert sanitized_html == "<p>Intro</p><p>Body</p>"

    def test_sanitize_post_html_rejects_non_string_values(self):
        with raises(TypeError, match="html_content"):
            sanitize_post_html(123)  # type: ignore[arg-type]


class TestConvertPostHTMLToMarkdown:
    def test_convert_post_html_to_markdown_returns_empty_string_for_blank_input(self):
        assert convert_post_html_to_markdown(None) == ""
        assert convert_post_html_to_markdown("   ") == ""

    def test_convert_post_html_to_markdown_converts_wordpress_html(self):
        markdown = convert_post_html_to_markdown(
            "<h2>Title</h2><p>Hello <strong>world</strong>.</p><ul><li>One</li><li>Two</li></ul>"
        )

        assert markdown == "## Title\n\nHello **world**.\n\n- One\n- Two"

    def test_convert_post_html_to_markdown_strips_script_content_before_conversion(
        self,
    ):
        markdown = convert_post_html_to_markdown(
            "<p>Keep</p><script>alert(1)</script><p>After</p>"
        )

        assert markdown == "Keep\n\nAfter"
