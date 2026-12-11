import SwiftUI
import SwiftData

/// Saisie rapide au crayon : on écrit « Boulangerie 4,20 », l'app remplit tout.
struct QuickInkView: View {
    var defaultDate: Date

    @Environment(\.dismiss) private var dismiss
    @Environment(\.modelContext) private var context
    @Query(sort: \BudgetCategory.sortOrder) private var categories: [BudgetCategory]

    @State private var draft = EntryDraft()
    @State private var recognized = ""
    @State private var clearToken = 0
    @State private var addedCount = 0
    @State private var confirmation: String?

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                // La zone d'écriture reste hors du formulaire pour ne pas défiler en écrivant.
                VStack(alignment: .leading, spacing: 8) {
                    HandwritingPad(placeholder: "Écris ici : Boulangerie 4,20",
                                   height: 190,
                                   onRecognized: apply,
                                   clearToken: $clearToken)
                    if !recognized.isEmpty {
                        Text("Lu : « \(recognized) »").font(.callout)
                    }
                    Text("Le montant est le dernier nombre écrit. Commence par « + » pour un revenu, par exemple « + Salaire 1850 ».")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                .padding()

                Form {
                    EntryFields(draft: $draft, categories: categories)

                    Section {
                        Button {
                            add()
                        } label: {
                            Label(draft.cents == nil ? "Écris un montant pour ajouter"
                                                     : "Ajouter \(Money.format(draft.cents ?? 0))",
                                  systemImage: "checkmark.circle.fill")
                                .font(.headline)
                                .frame(maxWidth: .infinity)
                        }
                        .disabled(draft.cents == nil)
                    }
                }
            }
            .background(Color(.systemGroupedBackground))
            .navigationTitle("Saisie au crayon")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(addedCount > 0 ? "Terminé" : "Fermer") { dismiss() }
                }
            }
            .overlay(alignment: .top) {
                if let confirmation {
                    Text(confirmation)
                        .font(.headline)
                        .padding(.horizontal, 20).padding(.vertical, 12)
                        .background(.green, in: Capsule())
                        .foregroundStyle(.white)
                        .padding(.top, 8)
                        .transition(.move(edge: .top).combined(with: .opacity))
                }
            }
            .onAppear { draft.date = defaultDate }
        }
    }

    private func apply(_ text: String) {
        recognized = text
        let parsed = HandwritingParser.parse(text)
        draft.isIncome = parsed.isIncome
        if let cents = parsed.cents { draft.amountText = Money.editText(cents) }
        draft.note = parsed.note
        if let guess = CategoryGuesser.guess(note: parsed.note, isIncome: parsed.isIncome, in: categories) {
            draft.category = guess
        } else if let c = draft.category, c.isIncome != parsed.isIncome {
            draft.category = nil
        }
    }

    private func add() {
        guard let cents = draft.cents, draft.save(into: nil, context: context) else { return }
        addedCount += 1
        let label = draft.note.isEmpty ? (draft.category?.name ?? "Opération") : draft.note
        withAnimation { confirmation = "✓ \(label) : \(Money.format(cents))" }
        // Prêt pour la ligne suivante, même date.
        let date = draft.date
        draft = EntryDraft()
        draft.date = date
        recognized = ""
        clearToken += 1
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            withAnimation { confirmation = nil }
        }
    }
}
