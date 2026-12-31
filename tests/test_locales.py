"""Tests for kardscm.locales — TOML-based locale loader."""

from __future__ import annotations

from pathlib import Path

import pytest

from kardscm.locales import (
    LANGUAGE_EN,
    LANGUAGE_RU,
    LANGUAGES,
    LanguageConfig,
    _build_registry,
)

# ---------------------------------------------------------------------------
# Minimal but complete EN fixture for tmp_path tests.
# Must contain ALL 8 sections and ALL top-level keys.
# ---------------------------------------------------------------------------
_MINIMAL_EN = """\
code = "en"
name = "English"
locale_key = "en-EN"
collection_sheet_name = "Collection"
export_headers = ["Nation", "Name"]
deck_headers = ["Card", "Qty"]
deck_metadata_labels = ["Name"]

[factions]
Soviet = "Soviet Union"

[types]
infantry = "Infantry"

[rarities]
Standard = "Standard"

[sets]
Base = "Base"

[abilities]
alpine = "Alpine"
mobilize = "Mobilize"
salvage = "Salvage"

[extra_abilities]
pincer = "Pincer"

[nation_display_names]
soviet = "Soviet"
finland = "Finnish"

[ui_strings]
page_title = "kardscm collection"
modal_close = "close"

[diff_headers]
title = "Sync diff"
new = "New cards"
"""


def _write(tmp_path: Path, name: str, content: str) -> None:
    (tmp_path / name).write_text(content, encoding="utf-8")


def _en(tmp_path: Path) -> None:
    _write(tmp_path, "en.toml", _MINIMAL_EN)


# ---------------------------------------------------------------------------
# Tests against the real shipped package locale files
# ---------------------------------------------------------------------------


def test_languages_registry_contains_en_and_ru() -> None:
    assert "en" in LANGUAGES
    assert "ru" in LANGUAGES
    assert LANGUAGES["en"] is LANGUAGE_EN
    assert LANGUAGES["ru"] is LANGUAGE_RU


def test_en_loads_complete() -> None:
    cfg = LANGUAGE_EN
    assert cfg.code == "en"
    assert cfg.faction_names != {}
    assert cfg.ability_names != {}
    assert cfg.ui_strings != {}
    assert cfg.diff_headers != {}
    assert cfg.fallback_warnings == []


def test_ru_loads_complete() -> None:
    cfg = LANGUAGE_RU
    assert cfg.code == "ru"
    assert cfg.fallback_warnings == []
    # Bug fixes that were applied in bootstrap
    assert cfg.nation_display_names["finland"] == "Финские"
    assert cfg.ability_names["mobilize"] == "Мобилизация"
    assert cfg.ability_names["salvage"] == "Утилизация"


# Listed by hand: a synergy added later may be named only in en.toml and ru.toml.
_FILTER_KEYS_NAMED_EVERYWHERE = {
    "[extra_abilities]",
    "extra_abilities.destruction",
    "extra_abilities.convert",
    "extra_abilities.naval",
    "extra_abilities.develop",
    "extra_abilities.forecast",
    "extra_abilities.support_orders",
    "extra_abilities.spitfire",
    "extra_abilities.light_infantry",
    "extra_abilities.sissi",
    "extra_abilities.routed_troops",
    "extra_abilities.resistance",
    "extra_abilities.t34",
    "extra_abilities.legions",
    "abilities.veteran",
    "ui_strings.filter_combat_keywords",
    "ui_strings.filter_other_abilities",
    "ui_strings.filter_mechanics",
    "ui_strings.filter_synergies",
}


_PAGE_KEYS_NAMED_EVERYWHERE = {
    f"ui_strings.{key}"
    for key in (
        "page_title",
        "search_placeholder",
        "toggle_spawnable",
        "toggle_reserved",
        "toggle_permanent",
        "toggle_exiles",
        "toggle_owned",
        "filter_nations",
        "filter_kredits",
        "filter_types",
        "filter_rarity",
        "filter_set",
        "filter_search",
        "filter_other",
        "filter_more",
        "sets_all",
        "sets_count",
        "found",
        "reset_all",
        "remove_filter",
        "to_filters",
        "nothing_found",
        "sort_by",
        "sort_kredits",
        "sort_faction",
        "sort_title",
        "sort_attack",
        "sort_defense",
        "view_cards",
        "view_table",
        "col_card",
        "col_owned",
        "badge_reserved",
        "rotation_label",
        "rotation_never",
        "rotation_leaves",
        "rotation_unknown",
    )
}


def test_english_has_every_page_text() -> None:
    names = {f"ui_strings.{key}" for key in LANGUAGE_EN.ui_strings}
    assert names >= _PAGE_KEYS_NAMED_EVERYWHERE


@pytest.mark.parametrize("lang", LANGUAGES.values(), ids=LANGUAGES.keys())
def test_every_locale_has_the_page_texts(lang: LanguageConfig) -> None:
    assert _PAGE_KEYS_NAMED_EVERYWHERE.isdisjoint(lang.fallback_warnings)


@pytest.mark.parametrize("lang", LANGUAGES.values(), ids=LANGUAGES.keys())
def test_every_locale_names_the_shipped_filters(lang: LanguageConfig) -> None:
    assert _FILTER_KEYS_NAMED_EVERYWHERE.isdisjoint(lang.fallback_warnings)


# The ability line of the card images, without the level. en and ru are left out:
# they were right before this table.
_ABILITY_KEYS = (
    "alpine ambush blitz bond covert fury guard heavyArmor intel "
    "mobilize pincer salvage shock smokescreen veteran"
).split()
_PRINTED_ABILITY_NAMES = {
    "de": "Alpin, Hinterhalt, Blitz, Bindung, Verdeckt, Schnellfeuer, Wache, "
    "Schwere Panzerung, Spionage, Mobilisieren, Zangenangriff, Bergung, Schock, "
    "Vernebelung, Veteran",
    "es": "Alpina, Emboscada, Blitz, Vínculo, Encubierta, Furia, Guardia, "
    "Blindaje pesado, Inteligencia, Movilizar, Pinza, Reutilización, Choque, "
    "Cortina de humo, Veterana",
    "fr": "Alpine, Embuscade, Blitz, Lien, Secret, Fureur, Garde, Blindage, "
    "Renseignement, Mobiliser, Tenaille, Récupération, Choc, Écran de fumée, Vétéran",
    "it": "Alpino, Imboscata, Blitz, Legame, Copertura, Furia, Guardia, "
    "Armatura Pesante, Intelligence, Mobilitazione, Tenaglia, Recupero, Shock, "
    "Cortina Fumogena, Veterano",
    "pt": "Alpino, Emboscada, Blitz, Vínculo, Encoberto, Fúria, Guarda, "
    "Armadura pesada, Inteligência, Mobilizar, Pinça, Recuperação, Choque, "
    "Cortina de fumaça, Veterano",
    "pl": "Jednostka alpejska, Zasadzka, Impet, Więź, Ukrycie, Furia, Straż, "
    "Ciężki Pancerz, Wywiad, Mobilizacja, Kleszcze, Odzyskaj, Wstrząs, "
    "Zasłona Dymna, Weteran",
    "ja": "山岳, 奇襲, 電撃, 絆, 隠密, フューリー, 護衛, 重装甲, 諜報, 動員, 挟撃, "
    "サルベージ, 衝撃, 煙幕, ベテラン",
    "ko": "알파인, 매복, 기습, 결속, 비밀, 분노, 근위, 중장갑, 정보, 집결, 협공, 노획, "
    "충격, 연막, 베테랑",
    "zh": "山地, 伏击, 闪击, 协力, 隐蔽, 奋战, 守护, 重甲, 情报, 动员, 钳击, 收缴, "
    "冲击, 烟幕, 老兵",
    "zh-Hant": "山地, 伏擊, 閃擊, 協力, 隱蔽, 奮戰, 守護, 重甲, 情報, 動員, 鉗擊, 收繳, "
    "衝擊, 煙幕, 老兵",
}

# Titles from the collection page of kards.com.
_SET_KEYS = (
    "Base CallToArms OceaniaStorm Homefront NavalWarfare BloodAndIron CovertOps "
    "WinterWar BrothersInArms TheatersOfWar WorldAtWar Legions Breakthrough Allegiance"
).split()
_OFFICIAL_SET_NAMES = {
    "de": "Basis, Zu den Waffen, Sturm Ozeaniens, Heimatfront, Krieg zur See, "
    "Blut & Eisen, Verdeckte Operationen, Winterkrieg, Waffenbrüder, "
    "Kriegsschauplätze, Welt im Krieg, Legionen, Durchbruch, Treue",
    "es": "Base, Llamamiento a las Armas, Tormenta Oceánica, Frente Interno, "
    "Guerra Naval, Sangre y Hierro, Operaciones Encubiertas, Guerra de Invierno, "
    "Hermanos de Armas, Teatros de operaciones, Mundo en Guerra, Legiones, Avance, "
    "Lealtad",
    "fr": "Base, Appel aux Armes, Tempête en Océanie, Front Intérieur, Guerre Navale, "
    "Du Fer et du Sang, Opérations Secrètes, Guerre d'Hiver, Frères d'Armes, "
    "Théâtres de Guerre, Monde en Guerre, Légions, Percée, Allégeance",
    "it": "Base, Chiamata alle Armi, Tempesta in Oceania, Fronte Interno, "
    "Guerra Navale, Ferro e Sangue, Operazioni Segrete, Guerra d'Inverno, "
    "Compagni d'Armi, Teatri di Guerra, Mondo in Guerra, Legioni, Breccia, Fedeltà",
    "pt": "Base, Chamado às Armas, Tempestade Oceânica, Frente Interna, Guerra Naval, "
    "Sangue & Ferro, Operações Secretas, Guerra de Inverno, Irmãos de Armas, "
    "Teatros de Guerra, Mundo em Guerra, Legiões, Avanço, Fidelidade",
    "pl": "Podstawowy, Wezwanie do broni, Burza w Oceanii, Front krajowy, "
    "Wojna morska, Krew i żelazo, Tajne operacje, Wojna zimowa, Towarzysze broni, "
    "W ogniu wojny, Świat w stanie wojny, Legiony, Przełom, Lojalność",
    "ja": "基地, 全軍結集, オセアニアストーム, 国内戦線, 海戦, 鉄血, 隠密作戦, 冬戦争, "
    "戦友, 戦域, 世界戦争, レギオン, 突破作戦, 忠誠",
    "ko": "기본, 총동원령, 오세아니아 폭풍, 본토 전선, 해상 전투, 피와 강철, 비밀 작전, "
    "겨울 전쟁, 전우, 전쟁, 세계는 전쟁 중, 군단, 돌파작전, 충성",
    "zh": "基礎, 战火号召, 澳新风暴, 国土阵线, 海战, 血与铁, 秘密行动, 冬季战争, 战友, "
    "战区, 世纪大战, 军团, 突破, 忠诚",
    "zh-Hant": "基礎, 戰火號召, 澳紐風暴, 國土陣線, 海戰, 血與鐵, 秘密行動, 冬季戰爭, "
    "戰友, 戰區, 世紀大戰, 軍團, 突破, 忠誠",
}


@pytest.mark.parametrize("code", _PRINTED_ABILITY_NAMES)
def test_ability_names_match_the_printed_cards(code: str) -> None:
    printed = dict(zip(_ABILITY_KEYS, _PRINTED_ABILITY_NAMES[code].split(", "), strict=True))
    # Japanese cards print the level right after the name.
    gap = "" if code == "ja" else " "
    for key in ("heavyArmor", "intel"):
        name = printed.pop(key)
        printed |= {f"{key}{level}": f"{name}{gap}{level}" for level in (1, 2, 3)}
    names = LANGUAGES[code].ability_names
    assert {key: names[key] for key in printed} == printed


@pytest.mark.parametrize("code", _OFFICIAL_SET_NAMES)
def test_set_names_match_the_official_site(code: str) -> None:
    official = dict(zip(_SET_KEYS, _OFFICIAL_SET_NAMES[code].split(", "), strict=True))
    names = LANGUAGES[code].set_names
    assert {key: names[key] for key in official} == official


def test_japanese_sissi_is_named_as_in_card_texts() -> None:
    assert LANGUAGES["ja"].extra_ability_names["sissi"] == "SISSI"


@pytest.mark.parametrize("lang", LANGUAGES.values(), ids=LANGUAGES.keys())
def test_set_and_ability_names_are_filled_and_distinct(lang: LanguageConfig) -> None:
    for names in (lang.set_names, lang.ability_names, lang.extra_ability_names):
        assert all(names.values())
        assert len(set(names.values())) == len(names)


# ---------------------------------------------------------------------------
# Tests using _build_registry(tmp_path) for isolation
# ---------------------------------------------------------------------------


def test_partial_language_per_key_fallback(tmp_path: Path) -> None:
    _en(tmp_path)
    _write(
        tmp_path,
        "xx.toml",
        '[abilities]\nalpine = "Alpinisch"\n',
    )
    registry = _build_registry(tmp_path)
    cfg = registry["xx"]
    assert cfg.ability_names["alpine"] == "Alpinisch"
    # 'mobilize' not present in xx.toml → EN fallback
    assert cfg.ability_names["mobilize"] == "Mobilize"
    assert "abilities.mobilize" in cfg.fallback_warnings
    assert "abilities.salvage" in cfg.fallback_warnings


def test_partial_language_section_fallback(tmp_path: Path) -> None:
    _en(tmp_path)
    # xx.toml has no sections at all
    _write(tmp_path, "xx.toml", 'code = "xx"\nname = "Test"\nlocale_key = "xx-XX"\n')
    registry = _build_registry(tmp_path)
    cfg = registry["xx"]
    en = registry["en"]
    assert cfg.ability_names == en.ability_names
    assert "[abilities]" in cfg.fallback_warnings


def test_broken_toml_falls_back(tmp_path: Path) -> None:
    _en(tmp_path)
    _write(tmp_path, "xx.toml", "not valid = toml !!!")
    registry = _build_registry(tmp_path)
    cfg = registry["xx"]
    en = registry["en"]
    assert cfg.ability_names == en.ability_names
    assert any("file unreadable:" in w for w in cfg.fallback_warnings)


def test_en_broken_raises(tmp_path: Path) -> None:
    _write(tmp_path, "en.toml", "not valid = toml !!!")
    with pytest.raises(SystemExit):
        _build_registry(tmp_path)


def test_en_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        _build_registry(tmp_path)


def test_en_incomplete_raises(tmp_path: Path) -> None:
    # en.toml is valid TOML but missing [types] section
    _write(
        tmp_path,
        "en.toml",
        'code = "en"\nname = "English"\nlocale_key = "en-EN"\n'
        'collection_sheet_name = "Collection"\n'
        "export_headers = []\ndeck_headers = []\ndeck_metadata_labels = []\n"
        '[factions]\nSoviet = "Soviet Union"\n'
        '[rarities]\nStandard = "Standard"\n'
        '[sets]\nBase = "Base"\n'
        '[abilities]\nalpine = "Alpine"\n'
        '[nation_display_names]\nsoviet = "Soviet"\n'
        '[ui_strings]\npage_title = "p"\n'
        '[diff_headers]\ntitle = "d"\n',
    )
    with pytest.raises(SystemExit):
        _build_registry(tmp_path)


def test_registry_built_from_filesystem(tmp_path: Path) -> None:
    _en(tmp_path)
    _write(
        tmp_path,
        "de.toml",
        'code = "de"\nname = "Deutsch"\nlocale_key = "de-DE"\n'
        'collection_sheet_name = "Sammlung"\n'
        "export_headers = []\ndeck_headers = []\ndeck_metadata_labels = []\n",
    )
    registry = _build_registry(tmp_path)
    assert "de" in registry
    assert registry["de"].code == "de"
    assert registry["de"].ability_names == registry["en"].ability_names  # EN fallback


def test_registry_skips_dotfiles(tmp_path: Path) -> None:
    _en(tmp_path)
    _write(tmp_path, ".draft.toml", 'code = "draft"\nname = "Draft"\n')
    registry = _build_registry(tmp_path)
    assert ".draft" not in registry
    assert "draft" not in registry


def test_en_scalar_wrong_type_raises(tmp_path: Path) -> None:
    # en.toml has a scalar field that is not a string (code = 123)
    _write(
        tmp_path,
        "en.toml",
        "code = 123\n"
        'name = "English"\nlocale_key = "en-EN"\ncollection_sheet_name = "Collection"\n'
        "export_headers = []\ndeck_headers = []\ndeck_metadata_labels = []\n"
        '[factions]\nSoviet = "Soviet Union"\n[types]\ninfantry = "Infantry"\n'
        '[rarities]\nStandard = "Standard"\n[sets]\nBase = "Base"\n'
        '[abilities]\nalpine = "Alpine"\n[nation_display_names]\nsoviet = "Soviet"\n'
        '[ui_strings]\npage_title = "p"\n[diff_headers]\ntitle = "d"\n',
    )
    with pytest.raises(SystemExit):
        _build_registry(tmp_path)


def test_en_list_field_wrong_type_raises(tmp_path: Path) -> None:
    # en.toml has export_headers as a plain string instead of a list
    _write(
        tmp_path,
        "en.toml",
        'code = "en"\nname = "English"\nlocale_key = "en-EN"\n'
        'collection_sheet_name = "Collection"\n'
        'export_headers = "Nation, Name"\ndeck_headers = []\ndeck_metadata_labels = []\n'
        '[factions]\nSoviet = "Soviet Union"\n[types]\ninfantry = "Infantry"\n'
        '[rarities]\nStandard = "Standard"\n[sets]\nBase = "Base"\n'
        '[abilities]\nalpine = "Alpine"\n[nation_display_names]\nsoviet = "Soviet"\n'
        '[ui_strings]\npage_title = "p"\n[diff_headers]\ntitle = "d"\n',
    )
    with pytest.raises(SystemExit):
        _build_registry(tmp_path)


def test_locale_code_body_differs_from_stem_warns(tmp_path: Path) -> None:
    # Non-EN TOML has `code` in body that differs from the file stem → warning recorded.
    _en(tmp_path)
    _write(
        tmp_path,
        "xx.toml",
        'code = "yy"\n'  # body says "yy" but stem is "xx"
        'name = "Test"\nlocale_key = "xx-XX"\ncollection_sheet_name = "Test"\n'
        "export_headers = []\ndeck_headers = []\ndeck_metadata_labels = []\n",
    )
    registry = _build_registry(tmp_path)
    cfg = registry["xx"]
    assert cfg.code == "xx"  # always from file stem
    assert "code" in cfg.fallback_warnings
