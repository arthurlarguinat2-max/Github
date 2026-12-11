import Foundation

enum Money {
    static let locale = Locale(identifier: "fr_FR")

    private static let currency: NumberFormatter = {
        let f = NumberFormatter()
        f.numberStyle = .currency
        f.currencyCode = "EUR"
        f.locale = locale
        return f
    }()

    private static let plain: NumberFormatter = {
        let f = NumberFormatter()
        f.numberStyle = .decimal
        f.locale = locale
        f.minimumFractionDigits = 2
        f.maximumFractionDigits = 2
        f.usesGroupingSeparator = false
        return f
    }()

    /// 123456 → « 1 234,56 € »
    static func format(_ cents: Int) -> String {
        currency.string(from: NSNumber(value: Double(cents) / 100)) ?? "\(cents / 100) €"
    }

    /// Montant précédé de + ou −.
    static func formatSigned(_ cents: Int) -> String {
        (cents >= 0 ? "+" : "−") + format(abs(cents))
    }

    /// 1250 → « 12,50 » (pour remplir un champ de saisie).
    static func editText(_ cents: Int) -> String {
        plain.string(from: NSNumber(value: Double(cents) / 100)) ?? ""
    }

    /// « 12,5 », « 12.50 € », « 1 200 » → centimes. nil si illisible.
    static func parseCents(_ text: String) -> Int? {
        var s = text.trimmingCharacters(in: .whitespacesAndNewlines)
        s = s.replacingOccurrences(of: "€", with: "")
        s = s.filter { !$0.isWhitespace && $0 != "\u{202F}" && $0 != "\u{00A0}" }
        s = s.replacingOccurrences(of: ",", with: ".")
        // Un seul séparateur décimal : le dernier point.
        let parts = s.split(separator: ".", omittingEmptySubsequences: false)
        if parts.count > 2 {
            s = parts.dropLast().joined() + "." + String(parts.last!)
        }
        guard !s.isEmpty, let value = Double(s), value.isFinite, value >= 0, value < 1_000_000_000 else {
            return nil
        }
        return Int((value * 100).rounded())
    }
}

/// Analyse une ligne écrite à la main : « Boulangerie 4,20 » ou « + Salaire 1800 ».
enum HandwritingParser {
    struct Result: Equatable {
        var cents: Int?
        var note: String
        var isIncome: Bool
    }

    private static let lookalikes: [Character: Character] = [
        "O": "0", "o": "0", "D": "0", "l": "1", "I": "1", "|": "1", "i": "1",
        "S": "5", "s": "5", "B": "8", "Z": "2", "z": "2", "g": "9", "q": "9",
    ]

    /// Corrige les confusions lettre/chiffre, seulement dans les mots qui contiennent déjà un chiffre.
    static func fixDigits(in token: String) -> String {
        guard token.contains(where: { $0.isNumber }) else { return token }
        return String(token.map { lookalikes[$0] ?? $0 })
    }

    static func parse(_ raw: String) -> Result {
        let text = raw.replacingOccurrences(of: "\n", with: " ")
            .trimmingCharacters(in: .whitespaces)
        var isIncome = text.hasPrefix("+")
        let tokens = text.split(separator: " ").map { fixDigits(in: String($0)) }

        let pattern = try! NSRegularExpression(pattern: "[+-]?\\d+(?:[.,]\\d{1,2})?")
        var amountIndex: Int?
        var cents: Int?
        // Le montant est le dernier nombre de la ligne.
        for (index, token) in tokens.enumerated().reversed() {
            let range = NSRange(token.startIndex..., in: token)
            if let match = pattern.firstMatch(in: token, range: range),
               let r = Range(match.range, in: token) {
                let number = String(token[r])
                if number.hasPrefix("+") { isIncome = true }
                cents = Money.parseCents(number.trimmingCharacters(in: CharacterSet(charactersIn: "+-")))
                amountIndex = index
                break
            }
        }

        var noteTokens = tokens
        if let i = amountIndex { noteTokens.remove(at: i) }
        let note = noteTokens.joined(separator: " ")
            .trimmingCharacters(in: CharacterSet(charactersIn: " +-€:=").union(.whitespaces))
        let cleanedNote = note.prefix(1).uppercased() + note.dropFirst()
        return Result(cents: cents, note: cleanedNote, isIncome: isIncome)
    }
}

/// Devine la catégorie à partir de la note (« boulangerie » → Courses).
enum CategoryGuesser {
    static let keywords: [String: [String]] = [
        "Courses": ["courses", "supermarche", "carrefour", "leclerc", "lidl", "auchan", "intermarche",
                    "monoprix", "franprix", "boulangerie", "pain", "marche", "epicerie", "picard", "aldi"],
        "Logement": ["loyer", "edf", "electricite", "gaz", "eau", "internet", "box", "charges",
                     "assurance", "habitation", "travaux", "ikea"],
        "Transport": ["essence", "carburant", "sncf", "train", "metro", "navigo", "uber", "taxi",
                      "bus", "peage", "parking", "velo", "garage", "tram", "avion"],
        "Restaurants": ["restaurant", "resto", "cafe", "bar", "mcdo", "burger", "pizza", "kebab",
                        "sushi", "dejeuner", "diner", "brasserie", "boulangerie-cafe", "deliveroo", "uber eats"],
        "Loisirs": ["cinema", "cine", "concert", "jeu", "livre", "sport", "musee", "sortie",
                    "vacances", "hotel", "voyage", "theatre", "piscine"],
        "Shopping": ["vetement", "vetements", "amazon", "zara", "chaussures", "fnac", "cadeau",
                     "decathlon", "h&m", "uniqlo"],
        "Santé": ["pharmacie", "medecin", "docteur", "dentiste", "mutuelle", "ophtalmo", "kine"],
        "Abonnements": ["netflix", "spotify", "abonnement", "forfait", "telephone", "disney",
                        "icloud", "youtube", "deezer", "canal", "prime", "free", "orange", "sfr", "bouygues"],
        "Salaire": ["salaire", "paie", "paye", "prime"],
        "Autres revenus": ["remboursement", "virement", "cadeau", "vente", "leboncoin", "vinted", "caf"],
    ]

    static func fold(_ s: String) -> String {
        s.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Money.locale)
    }

    static func guess(note: String, isIncome: Bool, in categories: [BudgetCategory]) -> BudgetCategory? {
        let candidates = categories.filter { $0.isIncome == isIncome }
        let text = fold(note)
        guard !text.isEmpty else { return nil }
        let words = Set(text.split(whereSeparator: { !$0.isLetter && $0 != "&" }).map(String.init))
        // 1. Le nom de la catégorie apparaît dans la note.
        if let direct = candidates.first(where: { text.contains(fold($0.name)) }) { return direct }
        // 2. Un mot-clé connu.
        for category in candidates {
            let keys = keywords[category.name] ?? []
            if keys.contains(where: { key in key.contains(" ") ? text.contains(key) : words.contains(key) }) {
                return category
            }
        }
        return nil
    }
}
