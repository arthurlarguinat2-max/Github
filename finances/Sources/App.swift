import SwiftUI
import SwiftData

@main
struct MesFinancesApp: App {
    var body: some Scene {
        WindowGroup {
            RootView()
        }
        .modelContainer(for: [BudgetCategory.self, FinanceEntry.self])
    }
}

struct RootView: View {
    @Environment(\.modelContext) private var context
    @State private var month = Date.now.startOfMonth

    var body: some View {
        TabView {
            JournalView(month: $month)
                .tabItem { Label("Journal", systemImage: "list.bullet.rectangle") }
            BudgetsView(month: $month)
                .tabItem { Label("Budgets", systemImage: "chart.bar.doc.horizontal") }
            ReportView(month: $month)
                .tabItem { Label("Bilan", systemImage: "chart.pie") }
            SettingsView()
                .tabItem { Label("Réglages", systemImage: "gearshape") }
        }
        .environment(\.locale, Money.locale)
        .task { DefaultData.seedIfNeeded(context) }
    }
}

/// « ‹  Décembre 2026  › »
struct MonthSwitcher: View {
    @Binding var month: Date

    var body: some View {
        HStack {
            Button { month = month.addingMonths(-1) } label: {
                Image(systemName: "chevron.left").font(.title3.weight(.semibold)).padding(8)
            }
            Spacer()
            VStack(spacing: 2) {
                Text(month.monthTitle).font(.title3.weight(.semibold))
                if !month.isSameMonth(as: .now) {
                    Button("Revenir à ce mois-ci") { month = Date.now.startOfMonth }
                        .font(.caption)
                }
            }
            Spacer()
            Button { month = month.addingMonths(1) } label: {
                Image(systemName: "chevron.right").font(.title3.weight(.semibold)).padding(8)
            }
        }
        .buttonStyle(.borderless)
    }
}

/// Petite carte chiffrée (Revenus, Dépenses…).
struct StatTile: View {
    var title: String
    var value: String
    var color: Color = .primary
    var systemImage: String

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Label(title, systemImage: systemImage)
                .font(.subheadline)
                .foregroundStyle(.secondary)
            Text(value)
                .font(.title2.weight(.bold))
                .fontDesign(.rounded)
                .foregroundStyle(color)
                .minimumScaleFactor(0.6)
                .lineLimit(1)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding()
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
    }
}

extension Date {
    /// Date proposée pour une nouvelle opération dans le mois affiché.
    static func suggested(in month: Date) -> Date {
        if month.isSameMonth(as: .now) { return .now }
        return Calendar.fr.date(byAdding: .hour, value: 12, to: month.startOfMonth) ?? month
    }
}
