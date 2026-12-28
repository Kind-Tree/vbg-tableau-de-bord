"""Maintenance de FFvolley (HTTP 503, page « Maintenance en cours ») : collecte verte, data.json intact.
Toute autre panne doit rester rouge."""
import io
import os
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
sys.path.insert(0, os.path.dirname(ICI))

import collect
import test_programme as P

MAINTENANCE = "<!DOCTYPE html><html><head><title>Maintenance en cours | FFvolley</title></head><body></body></html>"
PANNE = "<html><head><title>503 Service Temporarily Unavailable</title></head><body></body></html>"
ANCIEN = b'{"maj": "2026-12-21T15:01:39+01:00", "equipes": [], "coupes": []}'


class Reponse(io.BytesIO):
    status = 200


def erreur(url, code, corps):
    return urllib.error.HTTPError(url, code, "Service Temporarily Unavailable", {}, io.BytesIO(corps.encode("utf-8")))


class MaintenanceTest(unittest.TestCase):
    def lancer(self, reponse):
        """main() avec un faux réseau : reponse(url) retourne une page (str) ou (code HTTP, corps)."""
        urls = []

        def faux_urlopen(req, timeout=None):
            urls.append(req.full_url)
            r = reponse(req.full_url)
            if isinstance(r, tuple):
                raise erreur(req.full_url, *r)
            return Reponse(r.encode("cp1252"))

        with tempfile.TemporaryDirectory() as dossier:
            sortie = os.path.join(dossier, "data.json")
            with open(sortie, "wb") as f:
                f.write(ANCIEN)
            tampon = io.StringIO()
            with mock.patch.object(collect.urllib.request, "urlopen", side_effect=faux_urlopen), \
                    mock.patch.object(collect.time, "sleep"), mock.patch("sys.stdout", new=tampon), \
                    mock.patch.object(collect, "maintenant_paris", return_value=datetime(2026, 11, 19, 12, 0)):
                code = collect.main(["--out", sortie])
            with open(sortie, "rb") as f:
                return code, tampon.getvalue(), f.read(), urls

    def test_maintenance_partout_code_0_et_donnees_intactes(self):
        code, sortie, data, urls = self.lancer(lambda url: (503, MAINTENANCE))
        self.assertEqual(code, 0, sortie)
        self.assertIn("::warning::FFvolley est en maintenance", sortie)
        self.assertEqual(data, ANCIEN)
        self.assertEqual(len(urls), len(set(urls)), "une page en maintenance ne se redemande pas")

    def test_503_ordinaire_reste_rouge(self):
        code, sortie, data, _ = self.lancer(lambda url: (503, PANNE))
        self.assertEqual(code, 1, sortie)
        self.assertNotIn("::warning::", sortie)
        self.assertEqual(data, ANCIEN)

    def test_page_de_maintenance_sans_code_503_reste_rouge(self):
        code, sortie, _, _ = self.lancer(lambda url: (500, MAINTENANCE))
        self.assertEqual(code, 1, sortie)

    def test_une_seule_autre_panne_parmi_les_maintenances_reste_rouge(self):
        for autre in ("poule=3MF&", "poule=GMC&"):  # première et dernière poule lues
            code, sortie, _, _ = self.lancer(lambda url: (503, PANNE if autre in url else MAINTENANCE))
            self.assertEqual(code, 1, autre + sortie)

    def test_maintenance_en_cours_de_collecte_code_2_poules_lues_publiees(self):
        code, sortie, data, _ = self.lancer(
            lambda url: P.page(P.FIXTURE_19["3MF"]) if "poule=3MF&" in url else (503, MAINTENANCE))
        self.assertEqual(code, 2, sortie)
        self.assertNotEqual(data, ANCIEN)


if __name__ == "__main__":
    unittest.main()
