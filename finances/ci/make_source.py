#!/usr/bin/env python3
"""Writes the SideStore source JSON for Mes Finances.
Env: GITHUB_REPOSITORY, GITHUB_SHA, RELEASE_TAG, APP_VERSION, BUILD_NUMBER, IPA_PATH, CHANGELOG
"""
import datetime
import json
import os

repo = os.environ["GITHUB_REPOSITORY"]
sha = os.environ["GITHUB_SHA"]
tag = os.environ["RELEASE_TAG"]
ipa = os.environ["IPA_PATH"]
icon = (f"https://raw.githubusercontent.com/{repo}/{sha}/"
        "finances/Resources/Assets.xcassets/AppIcon.appiconset/icon_1024.png")
now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

source = {
    "name": "Mes Finances",
    "identifier": "io.github.mesfinances.source",
    "subtitle": "Versions de Mes Finances",
    "iconURL": icon,
    "tintColor": "#1AA97A",
    "apps": [{
        "name": "Mes Finances",
        "bundleIdentifier": "com.mesfinances.app",
        "developerName": "Mes Finances",
        "subtitle": "Dépenses, budgets et bilans, au crayon.",
        "localizedDescription": (
            "Note tes dépenses et revenus (au clavier ou à l'Apple Pencil), fixe des budgets "
            "par catégorie et suis ton bilan en graphiques. 100 % hors ligne."
        ),
        "iconURL": icon,
        "tintColor": "#1AA97A",
        "category": "utilities",
        "versions": [{
            "version": os.environ["APP_VERSION"],
            "buildVersion": os.environ["BUILD_NUMBER"],
            "date": now,
            "localizedDescription": os.environ.get("CHANGELOG", ""),
            "downloadURL": f"https://github.com/{repo}/releases/download/{tag}/MesFinances.ipa",
            "size": os.path.getsize(ipa),
            "minOSVersion": "17.0",
        }],
        "appPermissions": {"entitlements": [], "privacy": {}},
    }],
    "news": [],
}
print(json.dumps(source, ensure_ascii=False, indent=2))
