"""General, domain-agnostic intent-aware ranking helpers for Lockkeeper.

Separates requested actions and intended deliverables from incidental subject
matter or embedded payloads (e.g. a pasted email draft or manuscript paragraph),
and aligns candidate capability roles and language/subdomain scopes with the
active intents of the request.

Standard library only.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

# Umlaut folding mirrors capability_registry.fold_umlauts without importing it
# (avoids circular imports and keeps this module standalone and fast to test).
_UMLAUT_TABLE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
OFF_INTENT_MULTIPLIER = 0.18


def fold_text(text: str) -> str:
    return " ".join((text or "").lower().translate(_UMLAUT_TABLE).split())


# ---------------------------------------------------------------- directive vs payload

_CODE_FENCE_RE = re.compile(r"```([A-Za-z0-9_+#.-]*)\s*\n.*?```", re.S)
_DIRECTIVE_VERB_RE = re.compile(
    r"\b("
    r"write|draft|rewrite|rephrase|paraphrase|edit|polish|humanize|humanise|proofread|"
    r"revise|tighten|shorten|soften|improve|adapt|compose|translate|summarize|summarise|"
    r"make|turn|reply|respond|fix|debug|refactor|review|audit|explain|check|convert|"
    r"mach\w*|schreib\w*|umschreib\w*|formulier\w*|umformulier\w*|ueberarbeit\w*|"
    r"verbesser\w*|glaett\w*|kuerz\w*|anpass\w*|uebersetz\w*|fass\w*|pruef\w*|beheb\w*"
    r")\b"
)


def extract_directive_and_payload(raw_query: str) -> tuple[str, str, tuple[str, ...]]:
    """Split a user prompt into (directive_clause, embedded_payload, fence_langs).

    Users routinely submit an instruction followed by the text, draft, or code
    being operated on ("Make this email sound natural: Dear Mr. ..."). The
    directive expresses the requested action and deliverable; the embedded
    payload is data whose incidental nouns should not hijack intent.
    """
    text = (raw_query or "").strip()
    if not text:
        return "", "", ()

    fence_langs = tuple(
        lang.lower()
        for lang in _CODE_FENCE_RE.findall(text)
        if lang.strip()
    )
    without_fences = _CODE_FENCE_RE.sub(" ", text).strip()
    if without_fences != text and len(without_fences.split()) >= 3:
        payload_fences = " ".join(m.group(0) for m in _CODE_FENCE_RE.finditer(text))
        return without_fences, payload_fences, fence_langs

    # Multi-paragraph input: first paragraph is typically the instruction when it
    # contains a clear directive verb and at least 4 words.
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    if len(paragraphs) >= 2:
        head = paragraphs[0]
        if len(head.split()) >= 4 and _DIRECTIVE_VERB_RE.search(fold_text(head)):
            return head, "\n\n".join(paragraphs[1:]), fence_langs

    # Inline colon payload: "<directive>: <pasted text (>=4 words)>"
    colon_match = re.search(r":\s+", text)
    if colon_match:
        left = text[: colon_match.start()].strip()
        right = text[colon_match.end() :].strip()
        if (
            len(left.split()) >= 3
            and len(right.split()) >= 4
            and not right.lower().startswith(("http://", "https://"))
            and _DIRECTIVE_VERB_RE.search(fold_text(left))
        ):
            return left, right, fence_langs

    return text, "", fence_langs


# ---------------------------------------------------------------- intent taxonomy

# 1. Prose drafting / editing / humanizing / tone adjustment
_PROSE_STRONG_ACTION_RE = re.compile(
    r"\b("
    r"humaniz\w*|humanis\w*|proofread\w*|copyedit\w*|paraphras\w*|rephras\w*|"
    r"entki\w*|menschlicher\w*|natuerlicher\w*|umformulier\w*|umschreib\w*|"
    r"writing profile|voice profile|schreibstil|writing style"
    r")\b"
)
_PROSE_VERB_RE = re.compile(
    r"\b("
    r"write|draft|rewrite|edit|polish|revise|tighten|shorten|soften|improve|"
    r"make|turn|adapt|compose|reply|respond|translate|summarize|summarise|"
    r"schreib\w*|verfass\w*|formulier\w*|mach\w*|ueberarbeit\w*|verbesser\w*|"
    r"glaett\w*|kuerz\w*|anpass\w*|uebersetz\w*|antwort\w*"
    r")\b"
)
_PROSE_DELIVERABLE_RE = re.compile(
    r"\b("
    r"e-?mail|mail|message|nachricht|letter|brief|paragraph|absatz|abstract|"
    r"essay|post|draft|entwurf|prose|prosa|manuscript|manuskript|thesis|"
    r"dissertation|bachelorarbeit|masterarbeit|lab report|versuchsprotokoll|"
    r"rebuttal|cover letter|anschreiben|bewerbung|bio|memo|reply|antwort|"
    r"whatsapp|newsletter|article|artikel|blog|readme|documentation|"
    r"discussion|introduction|methods|conclusion|explanation|grant proposal|proposal|"
    r"text|tone|voice|tonfall|stil|investor update|outreach|announcement"
    r")\b"
)
_PROSE_STYLE_TARGET_RE = re.compile(
    r"\b("
    r"more human|sound natural|sounds natural|sound more natural|more natural|"
    r"less robotic|less stiff|more casual|more formal|more concise|warmer|"
    r"friendlier|lockerer|freundlicher|professioneller|persoenlicher|"
    r"weniger steif|weniger robotisch|authentischer|klingt|flussiger|fluessiger|"
    r"academic prose|natural prose|in my voice|my voice"
    r")\b"
)
_CODE_DELIVERABLE_RE = re.compile(
    r"\b("
    r"code|script|function|method|class|module|endpoint|api|query|sql|regex|"
    r"dockerfile|yaml|json|toml|config|test|tests|unit test|migration|schema|"
    r"component|hook|cli|binary|patch|diff|commit|pr|pull request"
    r")\b"
)

# 2. Literature / academic database search & synthesis
_LIT_ACTION_RE = re.compile(
    r"\b("
    r"search|find|fetch|query|look\s+up|lookup|retrieve|collect|survey|"
    r"scan|download|check|recherchier\w*|such\w*|finde\w*|sammle\w*"
    r")\b"
)
_LIT_TARGET_RE = re.compile(
    r"\b("
    r"paper|papers|literature|literatur|study|studies|studie|studien|"
    r"pubmed|arxiv|biorxiv|medrxiv|scihub|sci-hub|doi|preprint|preprints|"
    r"clinical\s+trials?|chembl|uniprot|pdb|gwas|clinvar|opentargets|"
    r"kinetics\s+papers?|bibliography|quellen|fachliteratur"
    r")\b"
)
_LIT_STANDALONE_RE = re.compile(
    r"\b("
    r"literature\s+review|literature\s+search|systematic\s+review|"
    r"literatursuche|literaturrecherche|pubmed|arxiv|scihub|sci-hub|"
    r"deep\s+research"
    r")\b"
)

# 3. Software engineering / debugging / testing / VCS
_SWE_ACTION_RE = re.compile(
    r"\b("
    r"fix|debug|debugging|implement|refactor|compile|build|lint|deploy|"
    r"commit|rebase|cherry-?pick|merge|pytest|unittest|vitest|jest|cargo|"
    r"npm|pnpm|yarn|docker|kubernetes|k8s|benchmark|profile|code\s+review|"
    r"pr\s+review|beheb\w*|debugg\w*"
    r")\b"
)
_SWE_TARGET_RE = re.compile(
    r"\b("
    r"bug|crash|hang|exception|traceback|stack\s+trace|null\s+check|"
    r"type\s+error|syntax\s+error|conflict|pull\s+request|diff|endpoint|"
    r"codebase|repository|repo|migration|schema|function|class|module|"
    r"script|compiler|linker|ci|pipeline|test\s+suite|regression|unit\s+test|"
    r"cargo\.toml|package\.json|pyproject\.toml|tsconfig\.json|dockerfile"
    r")\b|(?:^|[\s`'\"(/])[\w./-]+\.(?:py|ts|tsx|js|jsx|mjs|cjs|rs|go|java|kt|swift|cpp|cc|c|h|hpp|rb|php|cs|fs|sql|sh|toml|yaml|yml)\b"
)

# 4. Legal / statutory / financial advisory & analysis
_ADVISORY_RE = re.compile(
    r"\b("
    r"legal\s+advice|passenger\s+rights|compensation|refund\s+claim|statute|"
    r"liability|lawsuit|compliance|contract\s+review|shareholder\s+agreement|"
    r"vesting|leaver|tax\s+return|dcf|lbo|valuation|comps|earnings|"
    r"rechtsberatung|fahrgastrechte|fluggastrechte|anspruch|entschaedigung|"
    r"erstattung|klage|widerspruch|abmahnung|berufsrecht|gmbh|gmbhg|estg|"
    r"bgb|hgb|stgb|steuerrecht|arbeitsrecht|mietrecht|vertragspruefung|"
    r"gesellschaftsvertrag|deutsches\s+recht|german\s+law|german\s+tax|"
    r"german\s+contract"
    r")\b"
)
_ADVISORY_ACTION_RE = re.compile(
    r"^(?:please\s+)?(?:check|research|find|assess|evaluate|explain|calculate|"
    r"determine|compare|verify|review|investigate|look\s+up|pruef\w*|"
    r"erklaer\w*|recherchier\w*|berechn\w*)\b"
)
_TASK_CONNECTOR_RE = re.compile(r"\b(?:and\s+then|then|and|und\s+dann|dann|und)\b|[;]\s*")
_DATA_ACTION_RE = re.compile(r"\b(analy[sz]e|aggregate|compute|tabulate|plot|summari[sz]e|analysier\w*)\b")
_DATA_TARGET_RE = re.compile(r"\b(csv|spreadsheet|dataset|data\s+set|workbook|tabular\s+data)\b")


def starts_requested_action(clause: str) -> bool:
    """Distinguish an actionable phase from a conjunction joining nouns or examples."""
    text = re.sub(r"^(?:please\s+|then\s+|also\s+|bitte\s+|dann\s+)+", "", fold_text(clause))
    return any(pattern.match(text) for pattern in (
        _DIRECTIVE_VERB_RE, _PROSE_VERB_RE, _SWE_ACTION_RE, _LIT_ACTION_RE,
        _ADVISORY_ACTION_RE, _DATA_ACTION_RE,
    ))

# ---------------------------------------------------------------- language & narrow subdomain scoping

_LANGUAGE_PATTERNS: dict[str, re.Pattern[str]] = {
    "python": re.compile(r"\b(python|pytest|django|fastapi|flask|pydantic|pyproject\.toml)\b|\.py\b"),
    "typescript": re.compile(r"\b(typescript|tsx|tsconfig)\b|\.tsx?\b"),
    "javascript": re.compile(r"\b(javascript|node\.?js|nodejs|react|nextjs|next\.js|vite|vitest|jest|npm|pnpm|bun|nuxt|vue|angular)\b|\.m?jsx?\b"),
    "rust": re.compile(r"\b(rust|cargo|cargo\.toml|rustc|clippy)\b|\.rs\b"),
    "go": re.compile(r"\b(golang|go\.mod|goroutine)\b|\.go\b"),
    "kotlin": re.compile(r"\b(kotlin|kotest|ktor|kmp|gradle)\b|\.kts?\b"),
    "java": re.compile(r"\b(java|spring\s*boot|springboot|quarkus|hibernate|jpa|maven)\b|\.java\b"),
    "cpp": re.compile(r"\b(c\+\+|cpp|cmake|googletest|ctest)\b|\.(?:cpp|cc|cxx|hpp)\b"),
    "csharp": re.compile(r"\b(c#|csharp|\.net|dotnet|xunit)\b|\.cs\b"),
    "fsharp": re.compile(r"\b(f#|fsharp)\b|\.fs\b"),
    "swift": re.compile(r"\b(swift|swiftui|xcode|swiftpm)\b|\.swift\b"),
    "dart": re.compile(r"\b(dart|flutter)\b|\.dart\b"),
    "ruby": re.compile(r"\b(ruby|rails)\b|\.rb\b"),
    "php": re.compile(r"\b(php|laravel|phpunit)\b|\.php\b"),
    "perl": re.compile(r"\b(perl|cpan)\b|\.pl\b"),
    "solidity": re.compile(r"\b(solidity|foundry|hardhat|evm)\b|\.sol\b"),
}

# Compatible language families (e.g., TypeScript queries can match JS/React/Node skills).
_LANGUAGE_COMPAT: dict[str, frozenset[str]] = {
    "typescript": frozenset({"typescript", "javascript"}),
    "javascript": frozenset({"javascript", "typescript"}),
    "kotlin": frozenset({"kotlin", "java"}),
    "java": frozenset({"java", "kotlin"}),
}

_NARROW_SUBDOMAIN_PATTERNS: dict[str, re.Pattern[str]] = {
    "legal_practice": re.compile(r"\b(berufsrecht|brao|bora|rvg|rechtsanwalt|rechtsanwaelt|kanzlei|mandant\w*|schriftsatz|schriftsaetz\w*|klageschrift|gericht\w*|amtsgericht|richter|anwalts\w*|notar\w*|bar\s+law|legal\s+practice|(?:german|deutsches)[ -](?:law|recht))\b"),
    "fundraising_investor": re.compile(r"\b(fundraising|investor|pitch\s+deck|seed\s+round|series\s+[ab]|vc\b|venture\s+capital|term\s+sheet)\b"),
    "linkedin_social": re.compile(r"\b(linkedin|twitter|x\s+thread|tiktok|instagram|viral\s+post)\b"),
    "patent_ip": re.compile(r"\b(patent|uspto|trademark|prior\s+art)\b"),
    "sec_finance": re.compile(r"\b(sec\s+filing|10-k|10-q|edgar|earnings\s+call|equity\s+research|lbo|dcf)\b"),
    "sales_crm": re.compile(r"\b(salesforce|hubspot|apollo|zoominfo|sales\s+rep|cold\s+call|pipeline\s+forecast)\b"),
}


@dataclass(frozen=True)
class QueryIntentProfile:
    directive: str
    payload: str
    intents: frozenset[str]
    languages: frozenset[str]
    subdomains: frozenset[str]


def detect_languages(text: str, extra_langs: tuple[str, ...] = ()) -> frozenset[str]:
    folded = fold_text(text)
    found: set[str] = set()
    for lang, pattern in _LANGUAGE_PATTERNS.items():
        if pattern.search(folded):
            found.add(lang)
    alias_map = {
        "py": "python",
        "ts": "typescript",
        "tsx": "typescript",
        "js": "javascript",
        "jsx": "javascript",
        "rs": "rust",
        "kt": "kotlin",
        "cs": "csharp",
        "fs": "fsharp",
        "rb": "ruby",
        "sol": "solidity",
    }
    for raw in extra_langs:
        mapped = alias_map.get(raw.lower(), raw.lower())
        if mapped in _LANGUAGE_PATTERNS:
            found.add(mapped)
    return frozenset(found)


def detect_subdomains(text: str) -> frozenset[str]:
    folded = fold_text(text)
    return frozenset(
        name for name, pattern in _NARROW_SUBDOMAIN_PATTERNS.items() if pattern.search(folded)
    )


def _requests_prose(clause: str) -> bool:
    if not _PROSE_VERB_RE.search(clause):
        return False
    target = _PROSE_DELIVERABLE_RE.search(clause)
    code = _CODE_DELIVERABLE_RE.search(clause)
    return target is not None and (code is None or target.start() < code.start())


def classify_query_intent(raw_query: str) -> QueryIntentProfile:
    directive, payload, fence_langs = extract_directive_and_payload(raw_query)
    d_fold = fold_text(directive)
    full_fold = fold_text(raw_query)

    intents: set[str] = set()
    clauses = [part.strip() for part in _TASK_CONNECTOR_RE.split(d_fold)]

    # 1. Prose editing / drafting / humanizing
    has_prose_strong = bool(_PROSE_STRONG_ACTION_RE.search(d_fold))
    has_prose_style = bool(_PROSE_VERB_RE.search(d_fold) and _PROSE_STYLE_TARGET_RE.search(d_fold))
    # In "write a script to parse email", email is input, not the deliverable.
    if has_prose_strong or has_prose_style or any(map(_requests_prose, clauses)):
        intents.add("prose_editing")

    # 2. Literature / academic database search
    if _LIT_STANDALONE_RE.search(d_fold) or (_LIT_ACTION_RE.search(d_fold) and _LIT_TARGET_RE.search(d_fold)):
        intents.add("literature_research")

    # 3. Software engineering
    langs = detect_languages(directive, fence_langs)
    if not langs and payload and _SWE_TARGET_RE.search(full_fold):
        langs = detect_languages(raw_query, fence_langs)
    if (_SWE_ACTION_RE.search(d_fold) and (_SWE_TARGET_RE.search(d_fold) or bool(langs))) or (
        _SWE_TARGET_RE.search(d_fold) and not (intents == {"prose_editing"} and not langs)
    ):
        intents.add("software_engineering")

    if _DATA_ACTION_RE.search(d_fold) and _DATA_TARGET_RE.search(d_fold):
        intents.add("data_analysis")

    # 4. Legal / statutory / financial advisory
    if _ADVISORY_RE.search(d_fold) and (
        "prose_editing" not in intents or any(
            _ADVISORY_ACTION_RE.search(clause) and _ADVISORY_RE.search(clause)
            for clause in clauses
        )
    ):
        intents.add("domain_advisory")

    subdomains = detect_subdomains(directive)
    return QueryIntentProfile(
        directive=directive,
        payload=payload,
        intents=frozenset(intents),
        languages=langs,
        subdomains=subdomains,
    )


# ---------------------------------------------------------------- cross-lingual action/deliverable normalization

# General bilingual (DE -> EN) normalization for universal action and deliverable
# concepts only (never topic/domain nouns), so non-English prompts can match
# English capability descriptions and embeddings without hardcoded hacks.
_CROSS_LINGUAL_CONCEPTS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(?:e[-\u2010\u2011])?mail\b"), ("email",)),
    (re.compile(r"\bnachricht\w*\b"), ("message",)),
    (re.compile(r"\b(brief|anschreiben|bewerbung)\b"), ("letter",)),
    (re.compile(r"\b(absatz|absaetze)\b"), ("paragraph",)),
    (re.compile(r"\bentwurf\b"), ("draft",)),
    (re.compile(r"\b(menschlicher\w*|natuerlicher\w*|entki\w*|authentischer\w*)\b"), ("humanize", "natural", "writing")),
    (re.compile(r"\b(umformulier\w*|umschreib\w*|ueberarbeit\w*|glaett\w*|fluessiger\w*)\b"), ("rewrite", "polish", "prose")),
    (re.compile(r"\b(lockerer\w*|freundlicher\w*|persoenlicher\w*|weniger\s+steif|weniger\s+robotisch)\b"), ("casual", "warm", "humanize")),
    (re.compile(r"\b(schreibstil|tonfall)\b"), ("writing", "voice", "style")),
    (re.compile(r"\b(versuchsprotokoll|laborbericht)\b"), ("lab", "report", "academic")),
    (re.compile(r"\b(bachelorarbeit|masterarbeit|manuskript)\b"), ("thesis", "manuscript", "academic")),
    (re.compile(r"\b(literatursuche|literaturrecherche)\b"), ("literature", "search", "papers")),
    (re.compile(r"\b(studie|studien|fachliteratur)\b"), ("studies", "papers", "literature")),
    (re.compile(r"\b(entschaedigung\w*|fahrgastrecht\w*|fluggastrecht\w*)\b"), ("compensation", "passenger", "rights")),
)


def cross_lingual_expansion_terms(text: str) -> tuple[str, ...]:
    """Return canonical English action/deliverable terms implied by non-English cues."""
    folded = fold_text(text)
    out: list[str] = []
    seen: set[str] = set()
    for pattern, expansions in _CROSS_LINGUAL_CONCEPTS:
        if pattern.search(folded):
            for term in expansions:
                if term not in seen:
                    seen.add(term)
                    out.append(term)
    return tuple(out)


# ---------------------------------------------------------------- record role classification

_REC_PROSE_STRONG_RE = re.compile(
    r"\b("
    r"humaniz\w*|prose|copyedit\w*|proofread\w*|"
    r"article-?writing|brand-?voice|personal-?writing|"
    r"academic\s+writing|writing\s+style|style\s+profile|editorial|"
    r"umformulier\w*|ghostwrit\w*|storytelling"
    r")\b"
)
_REC_PROSE_WEAK_RE = re.compile(r"\b(writing|rewrite|rewriting|polish)\b")
_REC_LIT_RE = re.compile(
    r"\b("
    r"literature-?search|literature-?review|pubmed|arxiv|scihub|biorxiv|"
    r"medrxiv|entrez|clinicaltrials|chembl|uniprot|opentargets|gwas|"
    r"clinvar|ensembl|encode|metabolights|reactome|quickgo|rcsb-?pdb|"
    r"alphafold|bindingdb|cbioportal|cellxgene|chebi|gnomad|hmdb|pharmgkb|"
    r"rnacentral|string-?skill|deep-?research|academic-?literature"
    r")\b"
)
_REC_SWE_RE = re.compile(
    r"\b("
    r"debugging|testing|tdd|code-?review|git-?workflow|worktree|build-?resolver|"
    r"frontend|backend|fullstack|typescript|javascript|python|rust|golang|"
    r"kotlin|java|spring\s*boot|quarkus|django|fastapi|laravel|rails|swift|"
    r"flutter|react|nextjs|vue|angular|docker|kubernetes|postgres|mysql|"
    r"redis|prisma|clickhouse|graphql|rest\s+api|e2e|playwright|security-?scan|"
    r"refactor|verification-?loop|coding-?standards|architecture"
    r")\b"
)
_REC_ADVISORY_RE = re.compile(
    r"\b("
    r"fahrgastrechte|fluggastrechte|rechtsberatung|berufsrecht|arbeitsrecht|"
    r"mietrecht|steuerrecht|handelsregister|amtsgericht|richter|anwalt|"
    r"kanzlei|mandant\w*|schriftsatz|schriftsaetz\w*|klageschrift|gericht\w*|"
    r"liquiditaetsplanung|gmbh|vesting|leaver|shareholder-?agreement|"
    r"gesellschaftsvertrag|dcf|lbo|comps|merger-?model|valuation|earnings|"
    r"equity-?research|fixed-?income|bond-?|swap-?curve|fx-?carry|tax-?loss|"
    r"kyc-?|nav-?tieout|gl-?recon|accrual-?schedule|covenant|distressed|"
    r"due-?diligence|dd-?meeting|ic-?memo|cim-?|private-?credit|portfolio-?"
    r")\b"
)
_REC_DATA_RE = re.compile(r"\b(csv|spreadsheets?|tabular\s+data|data[- ]analysis|dataframe|pandas)\b")

_REC_CATEGORY_ROLES: dict[str, str] = {
    "writing": "prose_editing",
    "content-writing": "prose_editing",
    "software-engineering": "software_engineering",
    "testing-security": "software_engineering",
    "devops-infra": "software_engineering",
    "legal": "domain_advisory",
    "finance": "domain_advisory",
    "investment-banking": "domain_advisory",
    "bio-research": "literature_research",
    "scientific-research": "literature_research",
}


RecordRole = tuple[frozenset[str], frozenset[str], frozenset[str]]


def classify_record_role(record: dict[str, Any]) -> RecordRole:
    """Return (roles, specialist_subdomains, explicit_languages) for a capability record."""
    name = fold_text(str(record.get("name", "")))
    desc = fold_text(str(record.get("description", "")))
    cat = fold_text(str(record.get("category", "")))
    name_and_desc = f"{name} {desc}"

    roles: set[str] = set()
    if _REC_LIT_RE.search(name_and_desc):
        roles.add("literature_research")
    if _REC_SWE_RE.search(name_and_desc):
        roles.add("software_engineering")
    if _REC_ADVISORY_RE.search(name_and_desc):
        roles.add("domain_advisory")
    if _REC_DATA_RE.search(name_and_desc):
        roles.add("data_analysis")

    # Treat strong prose signals unconditionally; treat generic "writing"/"rewrite"
    # as prose_editing only when the skill isn't a software/testing skill ("writing tests").
    if _REC_PROSE_STRONG_RE.search(name_and_desc):
        roles.add("prose_editing")
    elif _REC_PROSE_WEAK_RE.search(name_and_desc) and (
        "software_engineering" not in roles
        and cat not in {"software-engineering", "testing-security", "devops-infra"}
    ):
        roles.add("prose_editing")

    cat_role = _REC_CATEGORY_ROLES.get(cat)
    if cat_role and not roles:
        roles.add(cat_role)

    # A skill named/described/located in a narrow specialist domain is tagged with
    # its narrow subdomain so general capabilities win unless that niche is requested.
    path = str(record.get("source_path") or "").replace("\\", "/")
    path_hint = " ".join(path.rsplit("/", 5)[-5:]).replace("-", " ").replace("_", " ")
    subdomains = detect_subdomains(f"{name_and_desc} {path_hint}")
    if "legal_practice" in subdomains:
        roles.add("domain_advisory")

    # Only treat a capability as pinned to specific programming language(s) when its
    # NAME explicitly names the language (e.g. kotlin-review, rust-patterns, django-tdd).
    # Cross-language skills (systematic-debugging, git-workflow) stay language-neutral.
    languages = detect_languages(name)

    return frozenset(roles), subdomains, languages


def _languages_compatible(query_langs: frozenset[str], record_langs: frozenset[str]) -> bool:
    if not query_langs or not record_langs:
        return True
    expanded: set[str] = set()
    for lang in query_langs:
        expanded.update(_LANGUAGE_COMPAT.get(lang, frozenset({lang})))
    return bool(expanded & record_langs)


def intent_score_adjustment(
    record: dict[str, Any], profile: QueryIntentProfile, *, cached_role: RecordRole | None = None,
) -> tuple[float, float]:
    """Return (multiplier, additive_bonus) aligning a capability with the query's intents.

    Principles:
    - Requested action + deliverable > incidental subject matter.
    - Multi-intent queries preserve all active intents without cross-damping.
    - Narrow specialist templates do not outrank general capabilities unless
      their specialist domain is requested.
    - Explicit language/stack mismatches in coding tasks are damped.
    """
    if not profile.intents:
        return 1.0, 0.0

    rec_roles, rec_subdomains, rec_langs = cached_role if cached_role is not None else classify_record_role(record)

    # Language-stack mismatch on software tasks (e.g. kotlin-review on TypeScript+pytest)
    if (
        "software_engineering" in profile.intents
        and profile.languages
        and rec_langs
        and not _languages_compatible(profile.languages, rec_langs)
    ):
        return 0.35, 0.0

    # Narrow specialist subdomain mismatch (e.g. fundraising-email, german bar-law
    # email template) should yield to general capabilities even when its broad role
    # is untagged, whenever the user did not ask for that specialist subdomain.
    if rec_subdomains and not (rec_subdomains & profile.subdomains):
        if "domain_advisory" in rec_roles and "domain_advisory" not in profile.intents:
            return 0.15, 0.0
        return 0.35, 0.0

    if not rec_roles:
        return 1.0, 0.0

    matched_roles = rec_roles & profile.intents

    if matched_roles:
        bonus = 28.0
        # Extra alignment bonus when explicit programming language matches
        if (
            "software_engineering" in matched_roles
            and profile.languages
            and rec_langs
            and _languages_compatible(profile.languages, rec_langs)
        ):
            bonus += 12.0
        # Mild extra alignment when a capability is specifically scoped to the matched
        # intent (not a broad multi-domain catch-all with incidental overlap)
        if len(rec_roles) == 1:
            bonus += 6.0
        return 1.0, bonus

    # Record belongs solely to role(s) NOT requested by the user -> damp incidental topic hits.
    return OFF_INTENT_MULTIPLIER, 0.0
