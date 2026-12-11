import SwiftUI
import SwiftData

/// Brouillon d'une opération en cours de saisie.
struct EntryDraft {
    var isIncome = false
    var amountText = ""
    var category: BudgetCategory?
    var date = Date.now
    var note = ""

    var cents: Int? {
        guard let c = Money.parseCents(amountText), c > 0 else { return nil }
        return c
    }

    @discardableResult
    func save(into entry: FinanceEntry?, context: ModelContext) -> Bool {
        guard let cents else { return false }
        let target: FinanceEntry
        if let entry {
            target = entry
        } else {
            target = FinanceEntry()
            context.insert(target)
        }
        target.amountCents = cents
        target.isIncome = isIncome
        target.date = date
        target.note = note.trimmingCharacters(in: .whitespacesAndNewlines)
        target.category = category
        try? context.save()
        return true
    }
}

/// Champs communs à la saisie au clavier et au crayon.
struct EntryFields: View {
    @Binding var draft: EntryDraft
    let categories: [BudgetCategory]

    var body: some View {
        Section {
            Picker("Type", selection: $draft.isIncome) {
                Text("Dépense").tag(false)
                Text("Revenu").tag(true)
            }
            .pickerStyle(.segmented)
            .onChange(of: draft.isIncome) { _, newValue in
                if let c = draft.category, c.isIncome != newValue { draft.category = nil }
            }

            HStack(alignment: .firstTextBaseline) {
                TextField("0,00", text: $draft.amountText)
                    .keyboardType(.decimalPad)
                    .font(.system(size: 40, weight: .bold, design: .rounded))
                Text("€").font(.title.weight(.semibold)).foregroundStyle(.secondary)
            }
        } footer: {
            Text("Astuce : avec l'Apple Pencil, tu peux écrire directement dans les champs (Griffonner).")
        }

        Section("Catégorie") {
            CategoryGrid(selection: $draft.category,
                         categories: categories.filter { $0.isIncome == draft.isIncome })
        }

        Section {
            DatePicker("Date", selection: $draft.date, displayedComponents: .date)
            TextField("Note (facultatif)", text: $draft.note)
        }
    }
}

struct CategoryGrid: View {
    @Binding var selection: BudgetCategory?
    let categories: [BudgetCategory]

    var body: some View {
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 96), spacing: 10)], spacing: 10) {
            ForEach(categories) { category in
                let selected = selection === category
                let color = Color(hex: category.colorHex)
                Button {
                    selection = selected ? nil : category
                } label: {
                    VStack(spacing: 4) {
                        Text(category.emoji).font(.title2)
                        Text(category.name).font(.caption).lineLimit(1).minimumScaleFactor(0.7)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 10)
                    .background(color.opacity(selected ? 0.3 : 0.08),
                                in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous)
                        .stroke(selected ? color : .clear, lineWidth: 2))
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.vertical, 4)
    }
}

struct EntryEditor: View {
    let entry: FinanceEntry?
    var defaultDate: Date

    @Environment(\.dismiss) private var dismiss
    @Environment(\.modelContext) private var context
    @Query(sort: \BudgetCategory.sortOrder) private var categories: [BudgetCategory]
    @State private var draft = EntryDraft()
    @State private var loaded = false

    var body: some View {
        NavigationStack {
            Form {
                EntryFields(draft: $draft, categories: categories)
                if let entry {
                    Section {
                        Button("Supprimer l'opération", role: .destructive) {
                            context.delete(entry)
                            dismiss()
                        }
                    }
                }
            }
            .navigationTitle(entry == nil ? "Nouvelle opération" : "Modifier")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Annuler") { dismiss() } }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Enregistrer") {
                        if draft.save(into: entry, context: context) { dismiss() }
                    }
                    .disabled(draft.cents == nil)
                }
            }
            .onAppear(perform: load)
        }
    }

    private func load() {
        guard !loaded else { return }
        loaded = true
        if let entry {
            draft.isIncome = entry.isIncome
            draft.amountText = Money.editText(entry.amountCents)
            draft.category = entry.category
            draft.date = entry.date
            draft.note = entry.note
        } else {
            draft.date = defaultDate
        }
    }
}
