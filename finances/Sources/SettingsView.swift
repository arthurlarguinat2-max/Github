import SwiftUI
import SwiftData

struct SettingsView: View {
    @Environment(\.modelContext) private var context
    @Query(sort: \BudgetCategory.sortOrder) private var categories: [BudgetCategory]
    @Query(sort: \FinanceEntry.date) private var entries: [FinanceEntry]
    @State private var newCategoryIsIncome: Bool?

    var body: some View {
        NavigationStack {
            List {
                categorySection(title: "Catégories de dépenses", isIncome: false)
                categorySection(title: "Catégories de revenus", isIncome: true)

                Section {
                    if let url = csvFile() {
                        ShareLink(item: url) {
                            Label("Exporter en CSV (Excel, Numbers)", systemImage: "square.and.arrow.up")
                        }
                    }
                } header: {
                    Text("Données")
                } footer: {
                    Text("\(entries.count) opération(s). Tes données restent sur cet appareil : aucun compte, aucune connexion.")
                }

                Section("À propos") {
                    LabeledContent("Version", value: Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "—")
                }
            }
            .navigationTitle("Réglages")
            .sheet(item: Binding(
                get: { newCategoryIsIncome.map { NewCategoryKind(isIncome: $0) } },
                set: { newCategoryIsIncome = $0?.isIncome })) { kind in
                CategoryEditor(category: nil, isIncome: kind.isIncome)
            }
        }
    }

    private struct NewCategoryKind: Identifiable {
        let isIncome: Bool
        var id: Bool { isIncome }
    }

    private func categorySection(title: String, isIncome: Bool) -> some View {
        Section(title) {
            ForEach(categories.filter { $0.isIncome == isIncome }) { category in
                NavigationLink {
                    CategoryEditor(category: category, isIncome: isIncome)
                } label: {
                    HStack {
                        Text(category.emoji)
                            .frame(width: 34, height: 34)
                            .background(Color(hex: category.colorHex).opacity(0.2), in: Circle())
                        Text(category.name)
                        Spacer()
                        if category.budgetCents > 0 {
                            Text("\(Money.format(category.budgetCents))/mois")
                                .font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }
            }
            Button {
                newCategoryIsIncome = isIncome
            } label: {
                Label("Nouvelle catégorie", systemImage: "plus")
            }
        }
    }

    private func csvFile() -> URL? {
        func escape(_ s: String) -> String {
            "\"" + s.replacingOccurrences(of: "\"", with: "\"\"") + "\""
        }
        var lines = ["Date;Type;Catégorie;Montant;Note"]
        let dateStyle = Date.FormatStyle(locale: Money.locale).day(.twoDigits).month(.twoDigits).year()
        for e in entries {
            lines.append([
                e.date.formatted(dateStyle),
                e.isIncome ? "Revenu" : "Dépense",
                escape(e.category?.name ?? ""),
                Money.editText(e.signedCents),
                escape(e.note),
            ].joined(separator: ";"))
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("Mes Finances.csv")
        // BOM UTF-8 pour qu'Excel affiche bien les accents.
        let data = Data("\u{FEFF}".utf8) + Data(lines.joined(separator: "\n").utf8)
        do {
            try data.write(to: url, options: .atomic)
            return url
        } catch {
            return nil
        }
    }
}

struct CategoryEditor: View {
    let category: BudgetCategory?
    let isIncome: Bool

    @Environment(\.dismiss) private var dismiss
    @Environment(\.modelContext) private var context
    @Query(sort: \BudgetCategory.sortOrder) private var all: [BudgetCategory]

    @State private var name = ""
    @State private var emoji = "💶"
    @State private var color = Color(hex: "#1AA97A")
    @State private var budgetText = ""
    @State private var loaded = false
    @State private var confirmDelete = false

    private let suggestions = ["🛒", "🏠", "🚗", "🍽️", "🎮", "🛍️", "💊", "📱", "📦", "✈️", "🎓", "🐶",
                               "👶", "🎁", "💼", "💡", "⛽️", "☕️", "🏋️", "📚", "💶", "🏦", "🧾", "🎵"]

    var body: some View {
        Form {
            Section("Nom") {
                TextField("Nom de la catégorie", text: $name)
            }
            Section("Icône et couleur") {
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 44))], spacing: 8) {
                    ForEach(suggestions, id: \.self) { e in
                        Button { emoji = e } label: {
                            Text(e).font(.title2)
                                .frame(width: 44, height: 44)
                                .background(emoji == e ? color.opacity(0.3) : .clear, in: Circle())
                        }
                        .buttonStyle(.plain)
                    }
                }
                TextField("Ou tape un emoji", text: $emoji)
                ColorPicker("Couleur", selection: $color, supportsOpacity: false)
            }
            if !isIncome {
                Section {
                    HStack {
                        TextField("Aucun", text: $budgetText).keyboardType(.decimalPad)
                        Text("€ / mois").foregroundStyle(.secondary)
                    }
                } header: {
                    Text("Budget mensuel")
                }
            }
            if category != nil {
                Section {
                    Button("Supprimer la catégorie", role: .destructive) { confirmDelete = true }
                } footer: {
                    Text("Les opérations de cette catégorie sont conservées, « sans catégorie ».")
                }
            }
        }
        .navigationTitle(category == nil ? "Nouvelle catégorie" : "Catégorie")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if category == nil {
                ToolbarItem(placement: .cancellationAction) { Button("Annuler") { dismiss() } }
            }
            ToolbarItem(placement: .confirmationAction) {
                Button("Enregistrer", action: save)
                    .disabled(name.trimmingCharacters(in: .whitespaces).isEmpty)
            }
        }
        .confirmationDialog("Supprimer « \(name) » ?", isPresented: $confirmDelete, titleVisibility: .visible) {
            Button("Supprimer", role: .destructive) {
                if let category { context.delete(category) }
                dismiss()
            }
        }
        .onAppear(perform: load)
        .wrappedInNavigationIfNew(category == nil)
    }

    private func load() {
        guard !loaded else { return }
        loaded = true
        guard let category else { return }
        name = category.name
        emoji = category.emoji
        color = Color(hex: category.colorHex)
        budgetText = category.budgetCents > 0 ? Money.editText(category.budgetCents) : ""
    }

    private func save() {
        let target: BudgetCategory
        if let category {
            target = category
        } else {
            target = BudgetCategory(name: "", emoji: "", colorHex: "",
                                    isIncome: isIncome,
                                    sortOrder: (all.map(\.sortOrder).max() ?? 0) + 1)
            context.insert(target)
        }
        target.name = name.trimmingCharacters(in: .whitespaces)
        let trimmedEmoji = emoji.trimmingCharacters(in: .whitespaces)
        target.emoji = trimmedEmoji.isEmpty ? "💶" : String(trimmedEmoji.prefix(1))
        target.colorHex = color.hexString
        target.budgetCents = isIncome ? 0 : (Money.parseCents(budgetText) ?? 0)
        try? context.save()
        dismiss()
    }
}

private extension View {
    /// Une nouvelle catégorie s'ouvre en feuille : elle a besoin de sa propre barre de navigation.
    @ViewBuilder
    func wrappedInNavigationIfNew(_ isNew: Bool) -> some View {
        if isNew { NavigationStack { self } } else { self }
    }
}
