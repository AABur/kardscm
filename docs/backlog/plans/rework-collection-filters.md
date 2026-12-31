# Collection Filters Rework Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Regroup the ability filters the way the game does, define mechanics and synergies by rules in one TOML file, and bring the other filters in line with the official site.

**Architecture:** `kardscm/extra_abilities.py` loads rules from `kardscm/data/extra_abilities.toml` once at import and owns the list of keys. Storage turns the rules into the existing `extra_ability_*` columns, so the table, exports and admin form keep working. The web layer renders four ability groups and combines them in `web/queries.py`.

**Tech Stack:** Python 3.12, SQLite, FastAPI, Jinja2, HTMX, tomllib, pytest. No new dependencies.

**Spec:** `docs/backlog/rework-collection-filters.md`, section "Design". The rule table there is the source for every pattern.

## Global Constraints

- English only in project files; Russian only as locale values and test fixtures.
- Tests first; commit after each task. Commit messages: `type: description`, under 50 characters, no attribution lines.
- Work on branch `feat/collection-filters`, never on `main`. Do not touch `MOVE2PY313.md`.
- Never run a sync or the web UI against the repository's `collection.db`; use a copy.
- User-managed `quantity` survives every migration and sync.
- OR inside a group, AND between groups. 7+ selects every card that costs 7 or more.
- Adding a synergy later takes a section in the rules file and a name in `en.toml` and `ru.toml`. No test may pin the full list of keys.
- Baseline before the work: 486 tests pass, coverage 96%.

## Review Focus

1. The maintainer edits the rules file while `kardscm web` is running, then restarts: the new rule must apply. The stored hash must describe the rules that were loaded, not the file on disk (Task 1).
2. A typing mistake in the rules file, including `"\bT-34"` in double quotes, which TOML reads as a backspace character: a one-line message that names the section, no traceback (Task 1).
3. A card with no text, or with a title that has no English value: skipped, no crash (Task 1).
4. An existing database opened before the next sync: the page works, quantities are intact, Pincer and Veteran are empty (Task 2).
5. A Russian search typed with "е" instead of "ё" ("тяжелая броня"): finds Heavy Armor (Task 5).

---

### Task 1: Rule engine for mechanics and synergies

**Files:**
- Create: `kardscm/extra_abilities.py`, `tests/test_extra_ability_rules.py`
- Rename: `kardscm/storage/seed_extra_abilities.py` to `kardscm/storage/extra_ability_flags.py`
- Rewrite: `kardscm/data/extra_abilities.toml`, `tests/test_extra_abilities.py`
- Modify: `kardscm/constants.py` (drop `KNOWN_EXTRA_ABILITIES`), its importers (`storage/schema.py`, `storage/cards.py`, `storage/admin.py`, `web/queries.py`, `web/admin.py`, `web/routes_collection.py`, `export/collection.py`), `storage/database.py`, `storage/__init__.py`, `commands/sync.py`, `locales/en.toml`, `locales/ru.toml`
- Modify tests that use the `pincer` or `naval` extra key: `tests/web/test_queries.py`, `tests/web/test_routes.py`, `tests/test_admin_storage.py`, `tests/test_exporters.py`
- Delete: `scripts/discover_extra_abilities.py` (it only produced card lists for the old file format)

**Interfaces:**
- Produces, in `kardscm.extra_abilities`:
  - `ExtraAbilityRule` (frozen dataclass): `key: str`, `group: str`, `title: re.Pattern[str] | None`, `text: re.Pattern[str] | None`, method `matches(title_en: str, text_en: str) -> bool`
  - `parse_rules(raw: bytes) -> tuple[ExtraAbilityRule, ...]`, raises `ValueError`
  - `load_rules_or_exit(path: Path) -> tuple[tuple[ExtraAbilityRule, ...], str]`: rules and the SHA-256 of the same bytes; `sys.exit("FATAL: ...")` on any error, like `locales/__init__.py`
  - `RULES`, `RULES_SHA256`, `KNOWN_EXTRA_ABILITIES`, `MECHANICS`, `SYNERGIES` (the last three are key tuples in file order)
- Produces, in `kardscm.storage`: `apply_extra_ability_rules(conn, rules: Sequence[ExtraAbilityRule] | None = None) -> None`, replacing `apply_extra_abilities_seed`

- [ ] **Step 1: Create the branch**

```bash
git switch -c feat/collection-filters
```

- [ ] **Step 2: Write failing rule tests** in `tests/test_extra_ability_rules.py`

```python
def _rule(key):
    return next(r for r in RULES if r.key == key)


@pytest.mark.parametrize(
    ("key", "title", "text", "expected"),
    [
        ("t34", "T-34 1942", "", True),
        ("t34", "214th AMUR", "Your T-34 units have +1 Heavy Armor and operate for 1 less.", True),
        ("sissi", "DARK DEEDS", "Muster a SISSI unit. Draw a card.", True),
        ("legions", "5th LEGIONS REGIMENT", "", False),
        ("naval", "HMAS WARRAMUNGA", "", True),
        ("naval", "U-16", "", True),
        ("naval", "SEMPER FI", "Give them the Navy type.", False),
        ("support_orders", "FW 189", "add a PRODUCTION to your hand", True),
        ("support_orders", "PLAN WEST", "Muster two LEGIONS units.", False),
        ("spitfire", "SEAFIRE Mk XV", "", True),
        # The API sends a literal backslash-r-backslash-n, not a line break.
        ("destruction", "40 ROYAL MARINE", "Fight target enemy unit. \\r\\nDestruction: If", True),
        ("destruction", "OUT WITH THE OLD", "Trigger the destruction effects on a unit", False),
        ("t34", "", "", False),
    ],
)
def test_bundled_rules(key, title, text, expected):
    assert _rule(key).matches(title, text) is expected


def test_shipped_groups():
    # Subsets on purpose: adding a synergy to the file must not break a test.
    assert {"destruction", "convert", "naval", "develop", "forecast"} <= set(MECHANICS)
    assert {
        "support_orders",
        "spitfire",
        "light_infantry",
        "sissi",
        "routed_troops",
        "resistance",
        "t34",
        "legions",
    } <= set(SYNERGIES)
    assert KNOWN_EXTRA_ABILITIES == tuple(r.key for r in RULES)


def test_keys_keep_file_order():
    rules = parse_rules(
        b"[abilities.b]\ngroup='synergy'\ntitle='B'\n[abilities.a]\ngroup='synergy'\ntitle='A'"
    )
    assert [r.key for r in rules] == ["b", "a"]


@pytest.mark.parametrize(
    "body",
    [
        "[abilities.T34]\ngroup = 'synergy'\ntitle = 'T'",  # key is not [a-z][a-z0-9_]*
        "[abilities.bad]\ngroup = 'other'\ntitle = 'T'",  # unknown group
        "[abilities.bad]\ngroup = 'synergy'",  # neither title nor text
        "[abilities.bad]\ngroup = 'synergy'\ntext = '('",  # broken expression
        "[abilities.bad]\ngroup = 'synergy'\ntext = 5",  # not a string
        '[abilities.bad]\ngroup = "synergy"\ntext = "\\bT-34"',  # backspace, not \b
        "[abilities.bad]\ngroup = 'synergy'\ntitel = 'T'",  # unknown field
    ],
)
def test_bad_section_is_named(body):
    with pytest.raises(ValueError, match=r"abilities\.(T34|bad)"):
        parse_rules(body.encode())


def test_broken_file_exits_with_one_line(tmp_path):
    path = tmp_path / "rules.toml"
    path.write_text("[abilities.x\n")
    with pytest.raises(SystemExit, match="FATAL: .*rules.toml"):
        load_rules_or_exit(path)


def test_maintained_locales_name_every_rule():
    for lang in (LANGUAGE_EN, LANGUAGE_RU):
        assert set(KNOWN_EXTRA_ABILITIES) <= set(lang.extra_ability_names)
```

- [ ] **Step 3: Run** `uv run pytest tests/test_extra_ability_rules.py -v`. Expected: import error.
- [ ] **Step 4: Rewrite `extra_abilities.toml`** with the 13 sections, order, groups and patterns from the spec's rule table (plain `|`, single-quoted strings). The header comment explains: how to add a synergy (a section here, a name in `en.toml` and `ru.toml`, restart), single quotes for patterns, case-sensitive matching and `(?i)`.
- [ ] **Step 5: Implement `kardscm/extra_abilities.py`.** `matches` turns the literal `\r\n`, `\r` and `\n` sequences into line breaks first and uses `Pattern.search`. For control characters in a pattern the error text says to use single quotes.
- [ ] **Step 6: Replace the seed tests in `tests/test_extra_abilities.py`.** Keep `TestEnsureExtraAbilityColumns`; the rest becomes:

```python
def test_flags_follow_rules_and_reset(conn):
    # card_a titled T-34 1942, card_b titled OTHER with extra_ability_t34 = 1 set by hand
    apply_extra_ability_rules(conn)
    assert flags(conn, "t34") == {"card_a": 1, "card_b": 0}


@pytest.mark.parametrize(
    ("title", "text"), [("{}", None), ('{"ru-RU": "X"}', ""), ("not json", "{}")]
)
def test_card_without_english_text_is_skipped(conn, title, text): ...  # no exception, every flag 0


def test_changed_rules_apply_on_next_open(conn, monkeypatch):
    # insert a T-34 card after the first initialize_schema, then:
    monkeypatch.setattr(extra_ability_flags, "RULES_SHA256", "different")
    initialize_schema(conn)
    assert flags(conn, "t34") == {"card_a": 1}
    assert get_metadata(conn, "extra_abilities_seed_sha256") == "different"


def test_stored_hash_describes_loaded_rules(conn):
    # a running server must not record the hash of a file it has not loaded
    assert get_metadata(conn, "extra_abilities_seed_sha256") == RULES_SHA256
```

- [ ] **Step 7: Implement storage.** `apply_extra_ability_rules` reads `cardId, title, text` once, takes the English value with `extract_locale(raw, "en-EN")`, resets all flags, sets the matching ones. The staleness check compares the metadata value with `RULES_SHA256` and never reads the file. Keep the metadata key name.
- [ ] **Step 8: Switch importers and names.** `en.toml` `[extra_abilities]`: `destruction = "Destruction"`, `convert = "Convert"`, `naval = "Navy"`, `develop = "Develop"`, `forecast = "Forecast"`, `support_orders = "BLAST / PLAN / PRODUCTION"`, `spitfire = "Spitfire"`, `light_infantry = "Light Infantry"`, `sissi = "SISSI"`, `routed_troops = "Routed Troops"`, `resistance = "Resistance"`, `t34 = "T-34"`, `legions = "Legions"`. `ru.toml`, same order: Уничтожение, Конвертация, Морская, Разработка, Прогноз, ВЗРЫВ / ПЛАН / ПРОИЗВОДСТВО, Spitfire, Лёгкая пехота, SISSI, Разбитые войска, Сопротивление, Т-34, Легионы. In the existing tests replace extra key `pincer` with `legions` and the label "Naval" with "Navy".
- [ ] **Step 9: Run** `uv run pytest -q`, `uv run ruff check .`, `uv run mypy kardscm/`. Expected: all pass.
- [ ] **Step 10: Commit** `feat: define extra abilities by rules`

### Task 2: Pincer and Veteran from the API

**Files:**
- Modify: `kardscm/constants.py`, `kardscm/scraping/normalizer.py`, `kardscm/storage/schema.py`, `kardscm/storage/database.py`, `kardscm/locales/en.toml`, `kardscm/locales/ru.toml`
- Test: `tests/test_normalizer.py`, `tests/test_ability_columns.py`

**Interfaces:**
- Produces: `KNOWN_ABILITIES` with `"pincer"` (after `mobilize`) and `"veteran"` (last); `ATTRIBUTE_TO_ABILITY: dict[str, str] = {"BecomesVeteran": "veteran"}` in `constants.py`; `_ensure_ability_columns(conn)` in `storage/schema.py`

- [ ] **Step 1: Write failing tests**

```python
def test_pincer_and_veteran_come_from_attributes():
    card = normalize_card(_make_node(attributes=["pincer", "BecomesVeteran:102_grenadier_vet"]))
    assert (card["ability_pincer"], card["ability_veteran"]) == (1, 1)


def test_veteran_version_is_not_marked():
    assert (
        normalize_card(_make_node(attributes=["VeteranOf:102_grenadier"]))["ability_veteran"] == 0
    )


def test_new_ability_columns_are_added_to_existing_db(tmp_path):
    # fresh DB, one card with quantity 3, then drop ability_pincer and ability_veteran
    initialize_schema(conn)
    card = fetch_cards(conn)[0]
    assert (card["quantity"], card["ability_pincer"], card["ability_veteran"]) == (3, 0, 0)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_normalizer.py tests/test_ability_columns.py -v`. Expected: the three new tests fail.
- [ ] **Step 3: Implement.** The normalizer looks up the part of the attribute before `:` in `ATTRIBUTE_TO_ABILITY`, falling back to the attribute itself. `initialize_schema` calls `_ensure_ability_columns` before anything reads the table. Names in `[abilities]`: Pincer and Veteran, Клещи and Ветеран.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: read pincer and veteran from the API`

### Task 3: Four ability groups

**Files:**
- Modify: `kardscm/web/constants.py`, `kardscm/web/queries.py`, `kardscm/web/routes_collection.py`, `kardscm/web/templates/_filters.html`, `kardscm/locales/en.toml`, `kardscm/locales/ru.toml`
- Test: `tests/web/test_queries.py`, `tests/web/test_routes.py`, `tests/test_constants.py`

**Interfaces:**
- Consumes: `MECHANICS`, `SYNERGIES` (Task 1), `KNOWN_ABILITIES` (Task 2)
- Produces, in `web/constants.py`:
  - `COMBAT_KEYWORDS = ("blitz", "guard", "smokescreen", "heavyArmor", "shock", "ambush", "fury")`
  - `OTHER_ABILITIES = ("bond", "veteran", "intel", "mobilize", "alpine", "covert", "salvage", "pincer")`
  - `ABILITY_LEVELS = {"heavyArmor": ("heavyArmor1", "heavyArmor2", "heavyArmor3"), "intel": ("intel1", "intel2", "intel3")}`
- `CardFilters` and the query parameters `abilities` and `extra_abilities` stay as they are; `_build_where` splits their values by group.

- [ ] **Step 1: Write failing tests**

```python
# test_constants.py: a new API ability cannot silently miss the filters
def test_every_ability_has_a_checkbox():
    shown = {
        k for key in COMBAT_KEYWORDS + OTHER_ABILITIES for k in ABILITY_LEVELS.get(key, (key,))
    }
    assert shown == set(KNOWN_ABILITIES)


# test_queries.py: cards a{blitz} b{guard} c{blitz, bond} d{heavyArmor2} e{blitz, extra t34} f{extra t34}
@pytest.mark.parametrize(
    ("abilities", "extras", "expected"),
    [
        (["blitz", "guard"], [], {"a", "b", "c", "e"}),  # OR inside a group
        (["blitz", "bond"], [], {"c"}),  # AND between groups
        (["blitz"], ["t34"], {"e"}),
        (["heavyArmor"], [], {"d"}),  # one checkbox, all levels
        (["bogus"], ["bogus"], {"a", "b", "c", "d", "e", "f"}),
    ],
)
def test_ability_groups(group_conn, abilities, extras, expected): ...
```

`test_mechanics_and_synergies_combine_with_and`: a card with `destruction` and `sissi` is found by both together; a card with only one of them is not. In `test_routes.py`, `test_index_shows_four_ability_groups`: legends "Combat Keywords", "Other abilities", "Mechanics", "Synergies" appear in this order; "Heavy Armor" appears as a checkbox label and "Heavy Armor 1" does not appear inside the filter form.

- [ ] **Step 2: Run** `uv run pytest tests/web tests/test_constants.py -v`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** The route passes `facets.ability_groups`, a list of `(legend, parameter name, [(value, label), ...])`, and the template renders it in one loop that replaces the two ability fieldsets. The label for a key in `ABILITY_LEVELS` is the level-1 name without its trailing number, so locales need no extra key. New `ui_strings`: `filter_combat_keywords`, `filter_other_abilities`, `filter_mechanics`, `filter_synergies`; Russian: Боевые ключевые слова, Другие способности, Механики, Синергии. Remove the unused `filter_abilities`; keep `filter_extra_abilities`, which the table and export use.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: group ability filters like the game`

### Task 4: Kredits, sets, types and Russian names

**Files:**
- Modify: `kardscm/web/constants.py`, `kardscm/web/queries.py`, `kardscm/web/routes_collection.py`, `kardscm/web/templates/_filters.html`, `kardscm/locales/ru.toml`
- Test: `tests/web/test_queries.py`, `tests/web/test_routes.py`, `tests/test_constants.py`

**Interfaces:**
- Produces, in `web/constants.py`: `KREDITS_OPEN_END = 7`; `KREDITS_OPTIONS: list[tuple[int, str]]` from `(0, "0")` to `(6, "6")`, then `(7, "7+")`, replacing `KREDITS_RANGE`; `SET_FILTERS`, which is `SETS` without `SPAWNABLE_SETS`

- [ ] **Step 1: Write failing tests**

```python
# cards that cost 2, 6, 7, 8 and 12
@pytest.mark.parametrize(
    ("selected", "expected"),
    [
        ([7], {7, 8, 12}),
        ([6], {6}),
        ([2, 7], {2, 7, 8, 12}),
    ],
)
def test_kredits_open_end(cost_conn, selected, expected): ...


def test_filter_order_follows_the_site():
    assert SET_FILTERS == [
        "Base",
        "CallToArms",
        "OceaniaStorm",
        "Homefront",
        "NavalWarfare",
        "BloodAndIron",
        "CovertOps",
        "WinterWar",
        "BrothersInArms",
        "TheatersOfWar",
        "WorldAtWar",
        "Legions",
        "Breakthrough",
        "Allegiance",
    ]
    assert SETS == [*SET_FILTERS, "Special", "OnlySpawnable"]  # the admin form keeps all sets
    assert TYPES == [
        "infantry",
        "artillery",
        "tank",
        "bomber",
        "fighter",
        "order",
        "countermeasure",
    ]


def test_russian_names_match_the_site():
    assert (LANGUAGE_RU.rarity_names["Limited"], LANGUAGE_RU.rarity_names["Special"]) == (
        "Ограниченная",
        "Особая",
    )
    assert (LANGUAGE_RU.set_names["Homefront"], LANGUAGE_RU.set_names["WorldAtWar"]) == (
        "Тыловой фронт",
        "Мир в войне",
    )
```

In `test_routes.py`: the index contains `7+` and has no set checkbox with the value `OnlySpawnable`.

- [ ] **Step 2: Run** the three test files. Expected: the new tests fail.
- [ ] **Step 3: Implement.** Any selected value of 7 or more becomes `kredits >= 7`, joined by OR with the exact values below 7.
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: align filters with the official site`

### Task 5: Search by ability name

**Files:**
- Modify: `kardscm/web/queries.py`, `kardscm/web/routes_collection.py`, `kardscm/locales/en.toml`, `kardscm/locales/ru.toml`
- Test: `tests/web/test_queries.py`, `tests/web/test_routes.py`

**Interfaces:**
- Produces, in `web/queries.py`: `ability_columns_for_query(text_query: str, lang: LanguageConfig) -> list[str]`; `query_cards(..., ability_columns: Sequence[str] = ())`, passed through `build_query` to `_build_where` and joined to the text search by OR

- [ ] **Step 1: Write failing tests**

```python
@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Охрана", ["ability_guard"]),
        ("охр", ["ability_guard"]),
        ("ох", []),  # shorter than three characters
        ("рана", []),  # not the start of the name
        ("тяжелая броня", ["ability_heavyArmor1", "ability_heavyArmor2", "ability_heavyArmor3"]),
        ("Конверт", ["extra_ability_convert"]),
        ("", []),
    ],
)
def test_ability_columns_for_query(query, expected):
    assert ability_columns_for_query(query, LANGUAGE_RU) == expected
```

In `test_routes.py`: `GET /cards?q=Blitz` returns "Soviet Rifles", which has Blitz as an attribute and not in its title or text; `q=rifles` still finds it by title.

- [ ] **Step 2: Run** `uv run pytest tests/web -v`. Expected: the new tests fail.
- [ ] **Step 3: Implement.** Compare with `casefold()` and with "ё" replaced by "е" on both sides. Placeholder text: "name, text or ability…" and "название, текст или способность…".
- [ ] **Step 4: Run** `uv run pytest -q`. Expected: all pass.
- [ ] **Step 5: Commit** `feat: find cards by ability name in search`

### Task 6: Names in the other ten locales

**Files:**
- Modify: `kardscm/locales/{de,es,fr,it,pl,pt,ja,ko,zh,zh-Hant}.toml`
- Test: `tests/test_locales.py`

- [ ] **Step 1: Write a failing test:** for every locale in `LANGUAGES`, `fallback_warnings` contains neither the 13 shipped keys as `extra_abilities.<key>`, nor `[extra_abilities]`, nor `abilities.veteran`, nor `ui_strings.filter_{combat_keywords,other_abilities,mechanics,synergies}`. List the 13 keys in the test: a synergy added later may be named only in `en.toml` and `ru.toml`.
- [ ] **Step 2: Run** `uv run pytest tests/test_locales.py -v`. Expected: fail.
- [ ] **Step 3: Add the names.** Terms come from the official card texts and titles; "Other abilities", "Mechanics" and "Synergies" are our own wording. `t34` is "T-34" and `sissi` is "SISSI" unless listed. `pincer` stays on the English fallback: no card text shows its official name.

| Key | de | es | fr | it | pl | pt |
|---|---|---|---|---|---|---|
| `filter_combat_keywords` | Gefechts-Keywords | Palabras clave de combate | Capacités de combat | Abilità di combattimento | Słowa kluczowe walki | Palavras-chave de combate |
| `filter_other_abilities` | Weitere Fähigkeiten | Otras habilidades | Autres capacités | Altre abilità | Inne zdolności | Outras habilidades |
| `filter_mechanics` | Mechaniken | Mecánicas | Mécaniques | Meccaniche | Mechaniki | Mecânicas |
| `filter_synergies` | Synergien | Sinergias | Synergies | Sinergie | Synergie | Sinergias |
| `veteran` | Veteran | Veterana | Vétéran | Veterano | Weteran | Veterano |
| `destruction` | Zerstörung | Destrucción | Destruction | Distruzione | Zniszczenie | Destruição |
| `convert` | Umwandeln | Convertir | Convertir | Convertire | Przekształć | Converter |
| `naval` | Marine | Armada | Marine | Marina | Marynarka | Marinha |
| `develop` | Entwickeln | Desarrollar | Développer | Sviluppare | Rozwiń | Desenvolver |
| `forecast` | Vorhersage | Pronóstico | Prévision | Previsione | Prognoza | Previsão |
| `support_orders` | EXPLOSION / PLAN / PRODUKTION | EXPLOSIÓN / PLAN / PRODUCCIÓN | EXPLOSION / PLAN / PRODUCTION | ESPLOSIONE / PIANIFICAZIONE / PRODUZIONE | WYBUCH / PLAN / PRODUKCJA | EXPLOSÃO / PLANO / PRODUÇÃO |
| `spitfire` | Spitfire | Spitfire | Spitfire | Spitfire | Spitfire | Spitfire |
| `light_infantry` | Leichte Infanterie | Infantería ligera | Infanterie légère | Fanteria leggera | Lekka piechota | Infantaria leve |
| `routed_troops` | Versprengte Truppen | Tropas en desbandada | Troupes en déroute | Truppe in rotta | Rozgromione wojska | Tropas em fuga |
| `resistance` | Widerstand | Resistencia | Résistance | Resistenza | Opór | Resistência |
| `legions` | Legions | Legiones | Légions | Legioni | Legiony | Legiões |

| Key | ja | ko | zh | zh-Hant |
|---|---|---|---|---|
| `filter_combat_keywords` | 戦闘キーワード | 교전 키워드 | 对战词条 | 對戰詞條 |
| `filter_other_abilities` | その他の能力 | 기타 능력 | 其他能力 | 其他能力 |
| `filter_mechanics` | メカニクス | 메커니즘 | 机制 | 機制 |
| `filter_synergies` | シナジー | 시너지 | 配合 | 配合 |
| `veteran` | ベテラン | 베테랑 | 老兵 | 老兵 |
| `destruction` | 破壊時 | 파괴 | 亡计 | 亡計 |
| `convert` | 変換 | 변환 | 转换 | 轉換 |
| `naval` | 海軍 | 해군 | 海军 | 海軍 |
| `develop` | 開発 | 개발 | 开发 | 開發 |
| `forecast` | 予測 | 예보 | 预报 | 預報 |
| `support_orders` | 爆破 / 計画 / 生産 | 폭발 / 계획 / 생산 | 爆破 / 计划 / 生产 | 爆破 / 計畫 / 生產 |
| `spitfire` | スピットファイア | 스핏파이어 | 喷火 | 噴火 |
| `light_infantry` | 狙撃兵 | 경보병 | 轻步兵 | 輕步兵 |
| `sissi` | ゲリラ兵 | 핀란드 경보병 | 游击队员 | 游擊隊員 |
| `routed_troops` | 敗走部隊 | 패잔병 | 溃军 | 潰軍 |
| `resistance` | レジスタンス | 레지스탕스 | 抵抗 | 抵抗 |
| `legions` | 国内軍 | 군단 | 军团 | 軍團 |

- [ ] **Step 4: Run** `uv run pytest tests/test_locales.py -v`. Expected: pass.
- [ ] **Step 5: Commit** `feat: name new filters in all locales`

### Task 7: Docs, real data check, close the backlog item

**Files:**
- Modify: `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `CONTEXT.md`, `CHANGELOG.md`
- Create: `docs/backlog/wrong-names-in-locales.md`
- Delete: `docs/backlog/rework-collection-filters.md`, `docs/backlog/plans/rework-collection-filters.md`

- [ ] **Step 1: Check on real data.** Copy `collection.db` to a temporary directory and, from that directory, run `uv run --project <repository path> kardscm sync --yes`. Expected: no drift halt, the owned quantities equal those in the original, a second sync reports no changes. For cards that are not reserved and not in `SPAWNABLE_SETS`, the count per `extra_ability_*` column equals the "Active cards" column in the spec, `ability_veteran` is 22 and `ability_pincer` is 0. If the game has changed since 2026-12-29, explain each difference from the diff instead of editing the rule.
- [ ] **Step 2: Check in a browser** against that copy with `kardscm --lang ru web --no-browser`: four groups in order; Блиц + Т-34 narrows the list; 7+ shows 52 cards including KING TIGER; "Охрана" in the search box finds the Guard cards; Морская shows 24. Repeat the first check with `--lang en`.
- [ ] **Step 3: Update the docs.**
  - README: filter groups, OR and AND, 7+, search by ability, rules instead of curated tags (line 47), run a sync after upgrading to fill Pincer and Veteran.
  - CONTRIBUTING: rewrite "Extra Abilities" around rules, with the T-34 section as the example; drop the script and the constant; "New Factions And Card Sets" no longer needs card tags, but new ship prefixes go into `naval`; mention `_ensure_ability_columns` under "Database".
  - AGENTS.md: the ability key rule and the source map. CONTEXT.md: the "Ability" entry (extra abilities follow rules).
  - CHANGELOG `[Unreleased]`: added, changed and removed filters; correct the sentence saying `BecomesVeteran` never reaches the JSON export; note that `pincer` moved to `attributes`.
- [ ] **Step 4: Move the leftovers.** Create `wrong-names-in-locales.md` (`worth: yes`, `where: kardscm/locales`, `added: 2026-12-29`) from the spec's "Wrong names in other locales" section and the collection page link, plus the missing official name for Pincer.
- [ ] **Step 5: Run** `make check`. Expected: all pass, coverage not below 96%.
- [ ] **Step 6: Commit** the docs with `git rm` of the spec and this plan: `docs: describe filters, close backlog item`
- [ ] **Step 7: Stop and report.** Push and pull request only after the maintainer agrees. The project requires `Fixes #N` in every pull request and this work has no issue yet, so ask for one.
