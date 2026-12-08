"""Constantes métier partagées (rôles, types, statuts, catégories d'écarts)."""

ROLES = ("owner", "accountant", "clerk", "auditor")

# Permissions par rôle (vérifiées côté serveur à chaque requête).
PERMISSIONS: dict[str, frozenset[str]] = {
    "owner": frozenset(
        {
            "org.manage", "users.manage", "sources.view", "sources.manage",
            "import.view", "import.create", "tx.view", "tx.edit",
            "recon.view", "recon.create", "recon.decide", "recon.close",
            "duplicates.decide", "report.view", "export.create", "audit.view",
        }
    ),
    "accountant": frozenset(
        {
            "sources.view", "sources.manage", "import.view", "import.create",
            "tx.view", "tx.edit", "recon.view", "recon.create", "recon.decide",
            "recon.close", "duplicates.decide", "report.view", "export.create",
        }
    ),
    "clerk": frozenset({"sources.view", "import.view", "import.create", "tx.view", "tx.edit"}),
    "auditor": frozenset(
        {
            "sources.view", "import.view", "tx.view", "recon.view",
            "report.view", "export.create", "audit.view",
        }
    ),
}

SOURCE_TYPES = ("internal", "provider_statement", "manual", "api")

TX_TYPES = ("CREDIT", "DEBIT", "REVERSAL", "REFUND", "FEE", "ADJUSTMENT")
TX_STATUSES = ("SUCCESS", "PENDING", "FAILED", "REVERSED")

ANOMALY_TYPES = (
    "MISSING_INTERNAL", "MISSING_PROVIDER", "AMOUNT_MISMATCH", "DATE_MISMATCH",
    "STATUS_MISMATCH", "DUPLICATE_CANDIDATE", "FEE_VARIANCE", "REFUND_OR_REVERSAL",
    "CURRENCY_MISMATCH",
)
ANOMALY_STATUSES = ("open", "in_review", "resolved")
SEVERITIES = ("low", "medium", "high")

MATCH_DECISIONS = ("proposed", "confirmed", "rejected")
DUP_LEVELS = ("strong", "probable")
DUP_DECISIONS = ("to_review", "confirmed_duplicate", "distinct")

RULE_VERSION = "rules-1.0"

CURRENCIES = frozenset(
    "XOF XAF EUR USD GBP CHF CAD AUD JPY CNY INR AED SAR QAR KWD NGN GHS GMD GNF SLE LRD "
    "MAD TND DZD EGP LYD ZAR KES UGX TZS RWF BIF CDF MGA MUR SCR MWK ZMW MZN AOA ETB SDG "
    "SSP SOS DJF ERN CVE STN BWP NAD LSL SZL XPF BRL MXN ARS CLP COP PEN TRY RUB UAH PLN "
    "CZK HUF SEK NOK DKK ILS HKD SGD KRW THB VND IDR MYR PHP PKR BDT LKR".split()
)
