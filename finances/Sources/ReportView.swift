import SwiftUI
import SwiftData
import Charts

struct ReportView: View {
    @Binding var month: Date
    @Query(sort: \FinanceEntry.date, order: .reverse) private var allEntries: [FinanceEntry]

    private struct FlowPoint: Identifiable {
        let id = UUID()
        let label: String
        let kind: String
        let euros: Double
    }

    private struct BalancePoint: Identifiable {
        let id = UUID()
        let day: Date
        let euros: Double
    }

    var body: some View {
        let entries = Stats.entries(allEntries, in: month)
        let summary = Stats.summary(entries)
        let byCategory = Stats.expensesByCategory(entries)

        NavigationStack {
            ScrollView {
                VStack(spacing: 16) {
                    MonthSwitcher(month: $month)
                        .padding(.horizontal, 4)

                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 160), spacing: 12)], spacing: 12) {
                        StatTile(title: "Revenus", value: Money.format(summary.income),
                                 color: .green, systemImage: "arrow.down.circle")
                        StatTile(title: "Dépenses", value: Money.format(summary.expenses),
                                 color: .red, systemImage: "arrow.up.circle")
                        StatTile(title: "Solde", value: Money.formatSigned(summary.balance),
                                 color: summary.balance >= 0 ? .green : .red, systemImage: "equal.circle")
                        StatTile(title: "Épargne",
                                 value: summary.savingsRate.map { $0.formatted(.percent.precision(.fractionLength(0))) } ?? "—",
                                 systemImage: "banknote")
                    }

                    card("Où part l'argent") {
                        if byCategory.isEmpty {
                            Text("Aucune dépense ce mois-ci.")
                                .foregroundStyle(.secondary)
                                .frame(maxWidth: .infinity, minHeight: 120)
                        } else {
                            donut(byCategory, total: summary.expenses)
                            legend(byCategory, total: summary.expenses)
                        }
                    }

                    card("Revenus et dépenses sur 6 mois") {
                        Chart(flowSeries()) { point in
                            BarMark(x: .value("Mois", point.label),
                                    y: .value("Montant", point.euros))
                                .foregroundStyle(by: .value("Type", point.kind))
                                .position(by: .value("Type", point.kind))
                                .cornerRadius(4)
                        }
                        .chartForegroundStyleScale(["Revenus": Color.green, "Dépenses": Color.red])
                        .chartYAxis {
                            AxisMarks { value in
                                AxisGridLine()
                                AxisValueLabel {
                                    if let v = value.as(Double.self) { Text("\(Int(v)) €") }
                                }
                            }
                        }
                        .frame(height: 240)
                    }

                    card("Solde au fil du mois") {
                        let points = balanceSeries(entries)
                        if points.isEmpty {
                            Text("Pas encore d'opérations.")
                                .foregroundStyle(.secondary)
                                .frame(maxWidth: .infinity, minHeight: 120)
                        } else {
                            Chart(points) { p in
                                AreaMark(x: .value("Jour", p.day, unit: .day), y: .value("Solde", p.euros))
                                    .foregroundStyle(Color.accentColor.opacity(0.15))
                                    .interpolationMethod(.monotone)
                                LineMark(x: .value("Jour", p.day, unit: .day), y: .value("Solde", p.euros))
                                    .foregroundStyle(Color.accentColor)
                                    .interpolationMethod(.monotone)
                                RuleMark(y: .value("Zéro", 0))
                                    .foregroundStyle(Color.secondary.opacity(0.4))
                            }
                            .frame(height: 200)
                        }
                    }
                }
                .padding()
                .frame(maxWidth: 900)
                .frame(maxWidth: .infinity)
            }
            .background(Color(.systemGroupedBackground))
            .navigationTitle("Bilan")
        }
    }

    // MARK: - Morceaux

    private func card<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            Text(title).font(.headline)
            content()
        }
        .padding()
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(.secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 18, style: .continuous))
    }

    private func donut(_ totals: [CategoryTotal], total: Int) -> some View {
        ZStack {
            Chart(totals) { t in
                SectorMark(angle: .value("Montant", t.cents),
                           innerRadius: .ratio(0.62),
                           angularInset: 1.5)
                    .cornerRadius(4)
                    .foregroundStyle(t.color)
            }
            VStack(spacing: 2) {
                Text("Dépenses").font(.caption).foregroundStyle(.secondary)
                Text(Money.format(total)).font(.title3.weight(.bold)).fontDesign(.rounded)
            }
        }
        .frame(height: 240)
    }

    private func legend(_ totals: [CategoryTotal], total: Int) -> some View {
        VStack(spacing: 8) {
            ForEach(totals) { t in
                HStack {
                    Circle().fill(t.color).frame(width: 10, height: 10)
                    Text("\(t.emoji) \(t.name)")
                    Spacer()
                    Text(Money.format(t.cents)).fontDesign(.rounded)
                    Text((Double(t.cents) / Double(max(total, 1))).formatted(.percent.precision(.fractionLength(0))))
                        .foregroundStyle(.secondary)
                        .frame(width: 48, alignment: .trailing)
                }
                .font(.subheadline)
            }
        }
    }

    private func flowSeries() -> [FlowPoint] {
        var points: [FlowPoint] = []
        for offset in (0..<6).reversed() {
            let m = month.startOfMonth.addingMonths(-offset)
            let s = Stats.summary(Stats.entries(allEntries, in: m))
            let label = m.formatted(Date.FormatStyle(locale: Money.locale).month(.abbreviated))
            points.append(FlowPoint(label: label, kind: "Revenus", euros: Double(s.income) / 100))
            points.append(FlowPoint(label: label, kind: "Dépenses", euros: Double(s.expenses) / 100))
        }
        return points
    }

    private func balanceSeries(_ entries: [FinanceEntry]) -> [BalancePoint] {
        let byDay = Dictionary(grouping: entries) { Calendar.fr.startOfDay(for: $0.date) }
        var running = 0
        return byDay.keys.sorted().map { day in
            running += (byDay[day] ?? []).reduce(0) { $0 + $1.signedCents }
            return BalancePoint(day: day, euros: Double(running) / 100)
        }
    }
}
