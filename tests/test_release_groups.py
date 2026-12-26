"""Regression tests for bilingual highlights and update notice compatibility."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_release_notes as notes  # noqa: E402


BODY = """### Key Features & Highlights

**New features**

- Search

**Fixes**

- Print

<details>
<summary>Español</summary>

### Novedades destacadas

**Funciones nuevas**

- Buscar

**Correcciones**

- Imprimir

### Antes de instalar

- Excluded
</details>
"""


class ReleaseGroups(unittest.TestCase):
    def test_keep_audit_ids_and_exclude_installation(self):
        self.assertEqual(notes.group_errors(BODY), [])
        self.assertEqual(notes.parse_highlights(BODY, False), ["Search", "Print"])
        self.assertEqual(notes.parse_highlights(BODY, True), ["Buscar", "Imprimir"])

    def test_flat_historical_lists_remain_readable(self):
        old = "### Highlights\n\n- Search\n- Print\n"
        self.assertEqual(notes.parse_highlights(old, False), ["Search", "Print"])
        self.assertTrue(notes.group_errors(old))

    def test_reject_misleading_or_truncated_previews(self):
        for replacement in ("#### Fixes", "- **Fixes**", "**New features**", "  - Nested", "**Unknown**"):
            with self.subTest(replacement=replacement):
                self.assertTrue(notes.group_errors(BODY.replace("**Fixes**", replacement)))
        self.assertTrue(notes.group_errors(BODY.replace("- Print", "")))
        self.assertTrue(notes.group_errors(BODY.replace("- Search", "- Search\n- Share")))
        self.assertTrue(notes.group_errors(BODY.replace("**Fixes**\n\n", "**Fixes**\n")))
        self.assertTrue(notes.group_errors(BODY.replace("**Correcciones**", "**Seguridad**")))

    def test_single_maintenance_group(self):
        body = "### Highlights\n\n**Maintenance**\n\n- Packaging\n\n<details>\n" \
               "### Destacados\n\n**Mantenimiento**\n\n- Empaquetado\n\n</details>"
        self.assertEqual(notes.group_errors(body), [])
