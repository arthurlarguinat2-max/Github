import Foundation
import SwiftData

/// Une catégorie de dépenses ou de revenus, avec un budget mensuel facultatif.
@Model
final class BudgetCategory {
    var name: String = ""
    var emoji: String = "💶"
    var colorHex: String = "#1AA97A"
    /// Budget mensuel en centimes (0 = pas de budget).
    var budgetCents: Int = 0
    var isIncome: Bool = false
    var sortOrder: Int = 0
    @Relationship(deleteRule: .nullify, inverse: \FinanceEntry.category)
    var entries: [FinanceEntry]? = []

    init(name: String, emoji: String, colorHex: String,
         budgetCents: Int = 0, isIncome: Bool = false, sortOrder: Int = 0) {
        self.name = name
        self.emoji = emoji
        self.colorHex = colorHex
        self.budgetCents = budgetCents
        self.isIncome = isIncome
        self.sortOrder = sortOrder
    }
}

/// Une opération : une dépense ou un revenu.
@Model
final class FinanceEntry {
    /// Montant en centimes, toujours positif.
    var amountCents: Int = 0
    var isIncome: Bool = false
    var date: Date = Date.now
    var note: String = ""
    var category: BudgetCategory?

    init(amountCents: Int = 0, isIncome: Bool = false, date: Date = .now, note: String = "") {
        self.amountCents = amountCents
        self.isIncome = isIncome
        self.date = date
        self.note = note
    }

    /// Montant signé : négatif pour une dépense.
    var signedCents: Int { isIncome ? amountCents : -amountCents }

    var title: String {
        if !note.isEmpty { return note }
        return category?.name ?? (isIncome ? "Revenu" : "Dépense")
    }
}

enum DefaultData {
    static let categories: [(String, String, String, Bool)] = [
        ("Courses", "🛒", "#34A853", false),
        ("Logement", "🏠", "#3F86C6", false),
        ("Transport", "🚗", "#F29900", false),
        ("Restaurants", "🍽️", "#EA4335", false),
        ("Loisirs", "🎮", "#A142F4", false),
        ("Shopping", "🛍️", "#E91E63", false),
        ("Santé", "💊", "#00ACC1", false),
        ("Abonnements", "📱", "#5C6BC0", false),
        ("Divers", "📦", "#9E9E9E", false),
        ("Salaire", "💼", "#2E7D32", true),
        ("Autres revenus", "🎁", "#66BB6A", true),
    ]

    static func seedIfNeeded(_ context: ModelContext) {
        let key = "didSeedDefaultCategories"
        guard !UserDefaults.standard.bool(forKey: key) else { return }
        let count = (try? context.fetchCount(FetchDescriptor<BudgetCategory>())) ?? 0
        if count == 0 {
            for (index, item) in categories.enumerated() {
                context.insert(BudgetCategory(name: item.0, emoji: item.1, colorHex: item.2,
                                              isIncome: item.3, sortOrder: index))
            }
            try? context.save()
        }
        UserDefaults.standard.set(true, forKey: key)
    }
}
