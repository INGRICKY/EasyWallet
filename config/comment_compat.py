from comment.apps import CommentConfig


class EasyWalletCommentConfig(CommentConfig):
    # Keep third-party IDs aligned with upstream migrations (AutoField)
    # to prevent makemigrations --check from generating site-packages diffs.
    default_auto_field = "django.db.models.AutoField"
