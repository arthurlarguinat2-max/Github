import Foundation
import SwiftUI

extension Calendar {
    static var fr: Calendar {
        var c = Calendar(identifier: .gregorian)
        c.locale = Money.locale
        c.firstWeekday = 2
        return c
    }
}

extension Date {
    var startOfMonth: Date {
        Calendar.fr.dateInterval(of: .month, for: self)?.start ?? self
    }

    func addingMonths(_ n: Int) -> Date {
        Calendar.fr.date(byAdding: .month, value: n, to: self) ?? self
    }

    func isSameMonth(as other: Date) -> Bool {
        Calendar.fr.isDate(self, equalTo: other, toGranularity: .month)
    }

    /// « Décembre 2026 »
    var monthTitle: String {
        let s = formatted(Date.FormatStyle(locale: Money.locale).month(.wide).year())
        return s.prefix(1).uppercased() + s.dropFirst()
    }
}

struct CategoryTotal: Identifiable {
    let id: String
    let name: String
    let emoji: String
    let color: Color
    let cents: Int
}

struct MonthSummary {
    var income = 0
    var expenses = 0
    var balance: Int { income - expenses }
    /// Part des revenus mise de côté (nil sans revenus).
    var savingsRate: Double? { income > 0 ? Double(balance) / Double(income) : nil }
}

enum Stats {
    static func entries(_ all: [FinanceEntry], in month: Date) -> [FinanceEntry] {
        all.filter { $0.date.isSameMonth(as: month) }
    }

    static func summary(_ entries: [FinanceEntry]) -> MonthSummary {
        var s = MonthSummary()
        for e in entries {
            if e.isIncome { s.income += e.amountCents } else { s.expenses += e.amountCents }
        }
        return s
    }

    /// Total des dépenses par catégorie, du plus gros au plus petit.
    static func expensesByCategory(_ entries: [FinanceEntry]) -> [CategoryTotal] {
        var totals: [String: (BudgetCategory?, Int)] = [:]
        for e in entries where !e.isIncome {
            let key = e.category.map { "\($0.persistentModelID.hashValue)" } ?? "none"
            totals[key, default: (e.category, 0)].1 += e.amountCents
        }
        return totals.map { key, value in
            CategoryTotal(id: key,
                          name: value.0?.name ?? "Sans catégorie",
                          emoji: value.0?.emoji ?? "❔",
                          color: Color(hex: value.0?.colorHex ?? "#9E9E9E"),
                          cents: value.1)
        }
        .sorted { $0.cents > $1.cents }
    }

    static func spent(on category: BudgetCategory, in entries: [FinanceEntry]) -> Int {
        entries.filter { !$0.isIncome && $0.category === category }.reduce(0) { $0 + $1.amountCents }
    }

    /// Fraction du mois écoulée (1 pour un mois passé, 0 pour un mois futur).
    static func monthProgress(_ month: Date, now: Date = .now) -> Double {
        guard let interval = Calendar.fr.dateInterval(of: .month, for: month) else { return 1 }
        if now >= interval.end { return 1 }
        if now < interval.start { return 0 }
        return now.timeIntervalSince(interval.start) / interval.duration
    }
}

extension Color {
    init(hex: String) {
        var s = hex.trimmingCharacters(in: .whitespacesAndNewlines)
        if s.hasPrefix("#") { s.removeFirst() }
        var value: UInt64 = 0
        Scanner(string: s).scanHexInt64(&value)
        self.init(red: Double((value >> 16) & 0xFF) / 255,
                  green: Double((value >> 8) & 0xFF) / 255,
                  blue: Double(value & 0xFF) / 255)
    }

    var hexString: String {
        var r: CGFloat = 0, g: CGFloat = 0, b: CGFloat = 0, a: CGFloat = 0
        UIColor(self).getRed(&r, green: &g, blue: &b, alpha: &a)
        func byte(_ v: CGFloat) -> Int { Int((min(max(v, 0), 1) * 255).rounded()) }
        return String(format: "#%02X%02X%02X", byte(r), byte(g), byte(b))
    }
}
