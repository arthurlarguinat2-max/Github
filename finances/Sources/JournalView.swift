import SwiftUI
import SwiftData

struct JournalView: View {
    @Binding var month: Date
    @Environment(\.modelContext) private var context
    @Query(sort: \FinanceEntry.date, order: .reverse) private var allEntries: [FinanceEntry]

    @State private var showNew = false
    @State private var showInk = false
    @State private var editing: FinanceEntry?

    private var monthEntries: [FinanceEntry] { Stats.entries(allEntries, in: month) }

    private struct DayGroup: Identifiable {
        let day: Date
        let entries: [FinanceEntry]
        var id: Date { day }
    }

    private var days: [DayGroup] {
        let groups = Dictionary(grouping: monthEntries) { Calendar.fr.startOfDay(for: $0.date) }
        return groups.keys.sorted(by: >).map { DayGroup(day: $0, entries: groups[$0] ?? []) }
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    MonthSwitcher(month: $month)
                    let s = Stats.summary(monthEntries)
                    HStack(spacing: 12) {
                        StatTile(title: "Revenus", value: Money.format(s.income), color: .green, systemImage: "arrow.down.circle")
                        StatTile(title: "Dépenses", value: Money.format(s.expenses), color: .red, systemImage: "arrow.up.circle")
                        StatTile(title: "Solde", value: Money.formatSigned(s.balance),
                                 color: s.balance >= 0 ? .green : .red, systemImage: "equal.circle")
                    }
                    .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 8, trailing: 0))
                    .listRowBackground(Color.clear)
                }

                if monthEntries.isEmpty {
                    ContentUnavailableView {
                        Label("Aucune opération", systemImage: "tray")
                    } description: {
                        Text("Touche ✍️ pour écrire une dépense au crayon, par exemple « Boulangerie 4,20 », ou + pour la saisir au clavier.")
                    }
                    .listRowBackground(Color.clear)
                }

                ForEach(days) { group in
                    Section {
                        ForEach(group.entries) { entry in
                            Button { editing = entry } label: { EntryRow(entry: entry) }
                                .buttonStyle(.plain)
                        }
                        .onDelete { offsets in
                            for i in offsets { context.delete(group.entries[i]) }
                        }
                    } header: {
                        HStack {
                            Text(dayTitle(group.day))
                            Spacer()
                            Text(Money.formatSigned(group.entries.reduce(0) { $0 + $1.signedCents }))
                        }
                    }
                }
            }
            .listStyle(.insetGrouped)
            .navigationTitle("Journal")
            .toolbar {
                ToolbarItem(placement: .primaryAction) {
                    Button { showNew = true } label: { Label("Ajouter", systemImage: "plus") }
                }
            }
            .overlay(alignment: .bottomTrailing) {
                Button { showInk = true } label: {
                    Label("Écrire", systemImage: "pencil.and.scribble")
                        .font(.headline)
                        .padding(.horizontal, 22)
                        .padding(.vertical, 16)
                        .background(Color.accentColor, in: Capsule())
                        .foregroundStyle(.white)
                        .shadow(radius: 8, y: 4)
                }
                .padding(24)
            }
            .sheet(isPresented: $showNew) {
                EntryEditor(entry: nil, defaultDate: .suggested(in: month))
            }
            .sheet(item: $editing) { entry in
                EntryEditor(entry: entry, defaultDate: entry.date)
            }
            .fullScreenCover(isPresented: $showInk) {
                QuickInkView(defaultDate: .suggested(in: month))
            }
        }
    }

    private func dayTitle(_ day: Date) -> String {
        let cal = Calendar.fr
        if cal.isDateInToday(day) { return "Aujourd'hui" }
        if cal.isDateInYesterday(day) { return "Hier" }
        let s = day.formatted(Date.FormatStyle(locale: Money.locale).weekday(.wide).day().month(.wide))
        return s.prefix(1).uppercased() + s.dropFirst()
    }
}

struct EntryRow: View {
    let entry: FinanceEntry

    var body: some View {
        HStack(spacing: 12) {
            Text(entry.category?.emoji ?? "❔")
                .font(.title2)
                .frame(width: 44, height: 44)
                .background(Color(hex: entry.category?.colorHex ?? "#9E9E9E").opacity(0.18), in: Circle())
            VStack(alignment: .leading, spacing: 2) {
                Text(entry.title).font(.body.weight(.medium)).lineLimit(1)
                Text(entry.category?.name ?? "Sans catégorie")
                    .font(.caption).foregroundStyle(.secondary)
            }
            Spacer()
            Text(Money.formatSigned(entry.signedCents))
                .font(.body.weight(.semibold))
                .fontDesign(.rounded)
                .foregroundStyle(entry.isIncome ? .green : .primary)
        }
        .contentShape(Rectangle())
        .padding(.vertical, 2)
    }
}
