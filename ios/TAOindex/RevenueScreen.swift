import Charts
import SwiftUI

struct RevenueScreen: View {
    @EnvironmentObject private var store: Store
    @State private var link: WebLink?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    Text("What customers pay Bittensor subnets, shown as an annual run rate, and where it is heading over the next 12 months.")
                        .font(AppFont.text(15))
                        .foregroundStyle(Theme.muted)
                    if let r = store.revenue {
                        TotalCard(data: r)
                        RevenueChartCard(data: r)
                        ForecastCard(data: r)
                        SponsorSlot(placement: "revenue")
                        SubnetsCard(data: r, link: $link)
                        if let cats = r.categories, !cats.isEmpty { CategoriesCard(categories: cats) }
                        HowCard()
                        SourcesCard(sources: r.sources ?? [], link: $link)
                    } else {
                        Notice(text: store.failed.contains(.revenue) ? "Revenue figures could not be loaded. Pull down to try again." : "Loading revenue figures")
                    }
                }
                .padding(16)
            }
            .background(Theme.bg)
            .refreshable { await store.refresh(force: true) }
            .navigationTitle("TAOrevenues")
            .brandBar()
            .sheet(item: $link) { SafariView(url: $0.url).ignoresSafeArea() }
        }
    }
}

private struct TotalCard: View {
    let data: RevenueData

    private var lead: String {
        let t = data.total
        let other = data.subnets.contains { $0.netuid == nil }
        var s = "Customer revenue of \(t.subnets ?? data.subnets.count) named subnets\(other ? " and about 30 smaller ones" : ""), annualized from the latest month."
        if let p = t.previous, let c = t.changeVsPrevious {
            if p.source == "TAOindex estimate" {
                s += " That is \(Fmt.signed(c)) from \(Fmt.usd(p.runRate)) on \(Fmt.short(p.date))."
            } else {
                let name = (p.source ?? "An outside").replacingOccurrences(of: " Revenue Index", with: "")
                s += " \(name)'s index put it at \(Fmt.usd(p.runRate)) on \(Fmt.short(p.date)), with a different method."
            }
        }
        return s
    }

    var body: some View {
        Card {
            Text("Annual run rate, all subnets")
                .font(AppFont.medium(15, .subheadline))
                .foregroundStyle(Theme.muted)
            Text(Fmt.usd(data.total.runRate))
                .font(AppFont.display(56, .largeTitle))
                .foregroundStyle(Theme.ink)
            Text("Figures as of \(Fmt.long(data.asOf))")
                .font(AppFont.medium(14, .subheadline))
                .foregroundStyle(Theme.muted)
            Text(lead)
                .font(AppFont.text(15))
                .foregroundStyle(Theme.ink)
            if let e = data.emissions, let all = e.coverage {
                CoverageMeter(all: min(1, all), chain: min(1, e.coverageOnchain ?? 0))
                Text("Revenue equals \(Fmt.pct(all)) of the \(Fmt.usd(e.annualValue)) of TAO issued in a year, at a TAO price of $\(Int((e.taoUsd ?? 0).rounded())). \(Fmt.pct(e.coverageOnchain ?? 0)) is visible on chain as buybacks and Gamma payments.")
                    .font(AppFont.text(14, .subheadline))
                    .foregroundStyle(Theme.muted)
            }
        }
    }
}

private struct CoverageMeter: View {
    let all: Double
    let chain: Double

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            GeometryReader { geo in
                HStack(spacing: 2) {
                    Rectangle().fill(Theme.chain).frame(width: geo.size.width * chain)
                    Rectangle().fill(Theme.chainRest).frame(width: max(0, geo.size.width * (all - chain)))
                    Spacer(minLength: 0)
                }
                .background(Theme.track)
                .clipShape(Capsule())
            }
            .frame(height: 14)
            HStack(spacing: 14) {
                key(Theme.chain, "Visible on chain")
                key(Theme.chainRest, "Reported or estimated")
                key(Theme.track, "Rest of new TAO")
            }
            .font(AppFont.text(12, .caption))
            .foregroundStyle(Theme.muted)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("Revenue equals \(Fmt.pct(all)) of the value of new TAO; \(Fmt.pct(chain)) is visible on chain")
    }

    private func key(_ c: Color, _ s: String) -> some View {
        HStack(spacing: 5) {
            RoundedRectangle(cornerRadius: 3).fill(c).frame(width: 12, height: 12)
            Text(s).lineLimit(1)
        }
    }
}

private struct RevPoint: Identifiable {
    let day: Date
    let value: Double
    let low: Double?
    let high: Double?
    let forecast: Bool
    let own: Bool
    var id: String { "\(day.timeIntervalSince1970)\(forecast)" }
}

private struct RevenueChartCard: View {
    let data: RevenueData
    @State private var selected: Date?

    private var history: [RevPoint] {
        data.history.compactMap { h in
            Fmt.date(h.date).map { RevPoint(day: $0, value: h.runRate, low: nil, high: nil, forecast: false, own: h.method == "taoindex") }
        }
    }

    private var forecast: [RevPoint] {
        guard let f = data.forecast, f.available, let months = f.months, let last = history.last else { return [] }
        let start = RevPoint(day: last.day, value: last.value, low: last.value, high: last.value, forecast: true, own: true)
        return [start] + months.compactMap { m in
            Fmt.date(m.date).map { RevPoint(day: $0, value: m.base, low: m.low, high: m.high, forecast: true, own: true) }
        }
    }

    private var picked: RevPoint? {
        guard let s = selected else { return nil }
        let all = history + forecast.dropFirst()
        return all.min { abs($0.day.timeIntervalSince(s)) < abs($1.day.timeIntervalSince(s)) }
    }

    private func describe(_ p: RevPoint) -> String {
        if p.forecast, let lo = p.low, let hi = p.high {
            return "\(Fmt.month(p.day)): \(Fmt.usd(p.value)) in the base case, range \(Fmt.usd(lo)) to \(Fmt.usd(hi))"
        }
        return "\(Fmt.short(p.day)), \(Calendar(identifier: .gregorian).component(.year, from: p.day)): \(Fmt.usd(p.value)), \(p.own ? "TAOindex estimate" : "SubConnect index")"
    }

    var body: some View {
        Card(title: "Run rate and forecast") {
            Text(picked.map(describe) ?? "Touch the chart to see a month.")
                .font(AppFont.medium(14, .subheadline))
                .foregroundStyle(Theme.muted)
            Chart {
                ForEach(forecast) { p in
                    AreaMark(x: .value("Month", p.day),
                             yStart: .value("Low", p.low ?? p.value),
                             yEnd: .value("High", p.high ?? p.value))
                        .foregroundStyle(Theme.acc.opacity(0.13))
                }
                if let annual = data.emissions?.annualValue {
                    RuleMark(y: .value("Value of new TAO", annual))
                        .foregroundStyle(Theme.muted.opacity(0.7))
                        .lineStyle(StrokeStyle(lineWidth: 1, dash: [4, 4]))
                        .annotation(position: .top, alignment: .leading) {
                            Text("Value of new TAO a year, \(Fmt.usd(annual))")
                                .font(AppFont.text(11, .caption2))
                                .foregroundStyle(Theme.muted)
                        }
                }
                ForEach(history) { p in
                    LineMark(x: .value("Month", p.day), y: .value("Run rate", p.value), series: .value("Series", "Readings"))
                        .foregroundStyle(Theme.acc)
                        .lineStyle(StrokeStyle(lineWidth: 2.5))
                    PointMark(x: .value("Month", p.day), y: .value("Run rate", p.value))
                        .foregroundStyle(p.own ? Theme.acc : Theme.chainRest)
                        .symbolSize(p.own ? 70 : 50)
                }
                ForEach(forecast) { p in
                    LineMark(x: .value("Month", p.day), y: .value("Run rate", p.value), series: .value("Series", "Forecast"))
                        .foregroundStyle(Theme.acc)
                        .lineStyle(StrokeStyle(lineWidth: 2, dash: [6, 4]))
                }
                if let p = picked {
                    RuleMark(x: .value("Month", p.day))
                        .foregroundStyle(Theme.muted.opacity(0.5))
                }
            }
            .chartYAxis {
                AxisMarks(position: .leading) { v in
                    AxisGridLine().foregroundStyle(Theme.line)
                    AxisValueLabel {
                        if let d = v.as(Double.self) { Text(d == 0 ? "$0" : Fmt.usd(d)) }
                    }
                    .font(AppFont.text(11, .caption2))
                    .foregroundStyle(Theme.muted)
                }
            }
            .chartXAxis {
                AxisMarks(values: .stride(by: .month, count: 3)) { _ in
                    AxisGridLine().foregroundStyle(Theme.line)
                    AxisValueLabel(format: .dateTime.month(.abbreviated).year(.twoDigits))
                        .font(AppFont.text(11, .caption2))
                        .foregroundStyle(Theme.muted)
                }
            }
            .chartXSelection(value: $selected)
            .frame(height: 240)
            .accessibilityLabel("Annual run rate with the 12-month forecast")
            HStack(spacing: 14) {
                legend(dashed: false, "Readings")
                legend(dashed: true, "Forecast, base case")
                HStack(spacing: 5) {
                    RoundedRectangle(cornerRadius: 3).fill(Theme.acc.opacity(0.18)).frame(width: 14, height: 10)
                    Text("Low to high")
                }
            }
            .font(AppFont.text(12, .caption))
            .foregroundStyle(Theme.muted)
        }
    }

    private func legend(dashed: Bool, _ s: String) -> some View {
        HStack(spacing: 5) {
            Path { p in
                p.move(to: CGPoint(x: 0, y: 5))
                p.addLine(to: CGPoint(x: 20, y: 5))
            }
            .stroke(Theme.acc, style: StrokeStyle(lineWidth: 2, dash: dashed ? [5, 3] : []))
            .frame(width: 20, height: 10)
            Text(s)
        }
    }
}

private struct ForecastCard: View {
    let data: RevenueData

    var body: some View {
        if let f = data.forecast, f.available, let y = f.in12Months {
            Card(title: "Next 12 months") {
                HStack(alignment: .top, spacing: 16) {
                    figure("Run rate in 12 months", y.base, y.low, y.high)
                    if let n = f.next12MonthsRevenue {
                        figure("Revenue over the next 12 months", n.base, n.low, n.high)
                    }
                }
                Text("A mechanical projection from past figures, not a prediction. Not investment advice.")
                    .font(AppFont.text(13, .footnote))
                    .foregroundStyle(Theme.muted)
            }
        } else if let reason = data.forecast?.reason {
            Card(title: "Next 12 months") {
                Text(reason).font(AppFont.text(15)).foregroundStyle(Theme.muted)
            }
        }
    }

    private func figure(_ label: String, _ base: Double, _ low: Double, _ high: Double) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label)
                .font(AppFont.medium(13, .footnote))
                .foregroundStyle(Theme.muted)
                .fixedSize(horizontal: false, vertical: true)
            Text(Fmt.usd(base))
                .font(AppFont.display(28, .title))
                .foregroundStyle(Theme.ink)
            Text("Range \(Fmt.usd(low)) to \(Fmt.usd(high))")
                .font(AppFont.text(13, .footnote))
                .foregroundStyle(Theme.muted)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

private struct SubnetsCard: View {
    let data: RevenueData
    @Binding var link: WebLink?

    private func basis(_ s: SubnetRevenue) -> String {
        var parts: [String] = []
        if let c = s.category { parts.append(c) }
        switch s.basis {
        case "reported": parts.append("reported")
        case "onchain": parts.append("on chain")
        case "estimate": parts.append("estimate")
        default: break
        }
        if let c = s.confidence { parts.append("\(c.lowercased()) confidence") }
        return parts.joined(separator: ", ")
    }

    var body: some View {
        Card(title: "By subnet") {
            ForEach(data.subnets) { s in
                VStack(alignment: .leading, spacing: 6) {
                    HStack(alignment: .firstTextBaseline, spacing: 6) {
                        if let id = s.netuid {
                            Text("SN\(id)").font(AppFont.display(15, .subheadline)).foregroundStyle(Theme.acc)
                        }
                        Text(s.name).font(AppFont.bold(16)).foregroundStyle(Theme.ink)
                        Spacer()
                        Text(Fmt.usd(s.runRate)).font(AppFont.display(17, .headline)).foregroundStyle(Theme.ink)
                    }
                    HStack(alignment: .firstTextBaseline) {
                        Text(basis(s))
                        Spacer()
                        if let sh = s.share { Text("\(Fmt.pct(sh)) of total") }
                    }
                    .font(AppFont.text(13, .footnote))
                    .foregroundStyle(Theme.muted)
                    if let sh = s.share {
                        GeometryReader { geo in
                            ZStack(alignment: .leading) {
                                Capsule().fill(Theme.track)
                                Capsule().fill(Theme.acc).frame(width: max(4, geo.size.width * sh))
                            }
                        }
                        .frame(height: 6)
                    }
                    if let src = s.sources?.first(where: { WebLink($0.url) != nil }), let l = WebLink(src.url) {
                        Button("Source: \(src.name)") { link = l }
                            .font(AppFont.medium(13, .footnote))
                            .foregroundStyle(Theme.acc)
                            .buttonStyle(.plain)
                    }
                }
                .padding(.vertical, 4)
                if s.id != data.subnets.last?.id { Divider().overlay(Theme.line) }
            }
            Text("Reported figures are self-reported by the teams and not audited.")
                .font(AppFont.text(13, .footnote))
                .foregroundStyle(Theme.muted)
        }
    }
}

private struct CategoriesCard: View {
    let categories: [RevenueCategory]

    var body: some View {
        let top = max(categories.map(\.runRate).max() ?? 1, 1)
        Card(title: "By category") {
            ForEach(categories) { c in
                VStack(alignment: .leading, spacing: 5) {
                    HStack {
                        Text(c.name).font(AppFont.medium(15))
                        Spacer()
                        Text(Fmt.usd(c.runRate)).font(AppFont.bold(15))
                    }
                    .foregroundStyle(Theme.ink)
                    GeometryReader { geo in
                        ZStack(alignment: .leading) {
                            Capsule().fill(Theme.track)
                            Capsule().fill(Theme.chain).frame(width: max(4, geo.size.width * c.runRate / top))
                        }
                    }
                    .frame(height: 6)
                }
                .accessibilityElement(children: .combine)
            }
        }
    }
}

private struct HowCard: View {
    var body: some View {
        Card(title: "How the figures work") {
            VStack(alignment: .leading, spacing: 10) {
                Text("Reported is revenue a team publishes itself, usually on a dashboard. It is not audited.")
                Text("On chain is money anyone can check on the Bittensor chain: a subnet buying back its own token, and customers paying with Gamma credits. Real revenue is at least this much.")
                Text("Estimate is a third party's figure, such as the SubConnect Revenue Index, used only when a team publishes nothing.")
                Text("Each subnet counts its reported figure, or the estimate if nothing is reported, and never less than what shows on chain.")
            }
            .font(AppFont.text(15))
            .foregroundStyle(Theme.ink)
        }
    }
}

private struct SourcesCard: View {
    let sources: [NamedLink]
    @Binding var link: WebLink?

    var body: some View {
        if !sources.isEmpty {
            Card(title: "Sources") {
                ForEach(sources, id: \.self) { s in
                    if let l = WebLink(s.url) {
                        Button(s.name) { link = l }
                            .font(AppFont.medium(15))
                            .foregroundStyle(Theme.acc)
                            .buttonStyle(.plain)
                    } else {
                        Text(s.name).font(AppFont.text(15)).foregroundStyle(Theme.ink)
                    }
                }
                Disclaimer()
            }
        }
    }
}
