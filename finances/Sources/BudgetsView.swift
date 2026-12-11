import SwiftUI
import SwiftData

struct BudgetsView: View {
    @Binding var month: Date
    @Query(sort: \FinanceEntry.date, order: .reverse) private var allEntries: [FinanceEntry]
    @Query(filter: #Predicate<BudgetCategory> { !$0.isIncome }, sort: \BudgetCategory.sortOrder)
    private var categories: [BudgetCategory]
    @State private var editing: BudgetCategory?

    var body: some View {
        let entries = Stats.entries(allEntries, in: month)
        let progress = Stats.monthProgress(month)
        let budgeted = categories.filter { $0.budgetCents > 0 }
        let others = categories.filter { $0.budgetCents == 0 }
        let totalBudget = budgeted.reduce(0) { $0 + $1.budgetCents }
        let totalSpent = budgeted.reduce(0) { $0 + Stats.spent(on: $1, in: entries) }

        NavigationStack {
            List {
                Section { MonthSwitcher(month: $month) }

                if budgeted.isEmpty {
                    ContentUnavailableView {
                        Label("Pas encore de budget", systemImage: "target")
                    } description: {
                        Text("Touche une catégorie ci-dessous pour fixer une limite mensuelle.")
                    }
                } else {
                    Section("Total") {
                        BudgetRow(emoji: "💰", name: "Tous les budgets", color: .accentColor,
                                  spent: totalSpent, budget: totalBudget, monthProgress: progress)
                    }
                    Section("Par catégorie") {
                        ForEach(budgeted) { category in
                            Button { editing = category } label: {
                                BudgetRow(emoji: category.emoji, name: category.name,
                                          color: Color(hex: category.colorHex),
                                          spent: Stats.spent(on: category, in: entries),
                                          budget: category.budgetCents, monthProgress: progress)
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }

                if !others.isEmpty {
                    Section("Sans budget") {
                        ForEach(others) { category in
                            Button { editing = category } label: {
                                HStack {
                                    Text(category.emoji)
                                    Text(category.name)
                                    Spacer()
                                    Text(Money.format(Stats.spent(on: category, in: entries)))
                                        .foregroundStyle(.secondary)
                                    Image(systemName: "plus.circle").foregroundStyle(Color.accentColor)
                                }
                                .contentShape(Rectangle())
                            }
                            .buttonStyle(.plain)
                        }
                    }
                }
            }
            .navigationTitle("Budgets")
            .sheet(item: $editing) { BudgetEditSheet(category: $0) }
        }
    }
}

struct BudgetRow: View {
    var emoji: String
    var name: String
    var color: Color
    var spent: Int
    var budget: Int
    /// Fraction du mois écoulée, pour le repère « où je devrais en être ».
    var monthProgress: Double

    private var ratio: Double { budget > 0 ? Double(spent) / Double(budget) : 0 }

    private var barColor: Color {
        if ratio > 1 { return .red }
        if ratio > max(monthProgress, 0.0) + 0.1 && ratio > 0.8 { return .orange }
        return color
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(emoji)
                Text(name).font(.body.weight(.medium))
                Spacer()
                Text("\(Money.format(spent)) / \(Money.format(budget))")
                    .font(.subheadline).fontDesign(.rounded).foregroundStyle(.secondary)
            }
            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    Capsule().fill(Color(.tertiarySystemFill))
                    Capsule().fill(barColor)
                        .frame(width: geo.size.width * min(ratio, 1))
                    if monthProgress > 0 && monthProgress < 1 {
                        Rectangle()
                            .fill(Color.primary.opacity(0.55))
                            .frame(width: 2, height: 16)
                            .offset(x: geo.size.width * monthProgress - 1)
                    }
                }
            }
            .frame(height: 12)
            Group {
                if spent > budget {
                    Text("Dépassé de \(Money.format(spent - budget))").foregroundStyle(.red)
                } else {
                    Text("Reste \(Money.format(budget - spent))").foregroundStyle(.secondary)
                }
            }
            .font(.caption)
        }
        .padding(.vertical, 6)
        .contentShape(Rectangle())
    }
}

struct BudgetEditSheet: View {
    @Bindable var category: BudgetCategory
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    HStack(alignment: .firstTextBaseline) {
                        TextField("0", text: $text)
                            .keyboardType(.decimalPad)
                            .font(.system(size: 36, weight: .bold, design: .rounded))
                        Text("€ / mois").foregroundStyle(.secondary)
                    }
                } header: {
                    Text("\(category.emoji) \(category.name)")
                } footer: {
                    Text("Le trait vertical sur la barre montre où tu devrais en être à cette date du mois.")
                }
                if category.budgetCents > 0 {
                    Section {
                        Button("Retirer le budget", role: .destructive) {
                            category.budgetCents = 0
                            dismiss()
                        }
                    }
                }
            }
            .navigationTitle("Budget mensuel")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Annuler") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("OK") {
                        category.budgetCents = Money.parseCents(text) ?? 0
                        dismiss()
                    }
                }
            }
            .onAppear {
                text = category.budgetCents > 0 ? Money.editText(category.budgetCents) : ""
            }
        }
        .presentationDetents([.medium, .large])
    }
}
