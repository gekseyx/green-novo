from pathlib import Path
from unittest import TestCase


class DeployWorkflowTests(TestCase):
    """Контракт deploy.yml для обязательных управляющих команд backend."""

    def test_plants_reference_is_seeded_after_migrations(self):
        repo_root = Path(__file__).resolve().parents[2]
        workflow = (repo_root / ".github/workflows/deploy.yml").read_text(encoding="utf-8")

        migrate = ".venv/bin/python manage.py migrate --noinput"
        seed = ".venv/bin/python manage.py seed_plants_reference"
        collectstatic = ".venv/bin/python manage.py collectstatic --noinput --clear"

        self.assertIn(migrate, workflow)
        self.assertIn(seed, workflow)
        self.assertIn(collectstatic, workflow)
        self.assertLess(workflow.index(migrate), workflow.index(seed))
        self.assertLess(workflow.index(seed), workflow.index(collectstatic))
