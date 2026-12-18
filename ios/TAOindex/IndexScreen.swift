import Charts
import SwiftUI

struct IndexScreen: View {
    @EnvironmentObject private var store: Store
    @State private var link: WebLink?

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(spacing: 0) {
                        if let d = store.index {
                            Hero(data: d)
                            VStack(alignment: .leading, spacing: 16) {
                                HistoryCard(points: d.history)
                                GroupsCard(data: d)
                                SponsorSlot(placement: "index")
                                DriversCard(data: d, link: $link)
                                    .id("drivers")
                                ZonesCard()
                                MethodCard()
                            }
                            .padding(16)
                        } else {
                            LoadingHero(failed: store.failed.contains(.index))
                        }
                    }
                }
                .background(
                    VStack(spacing: 0) {
                        Theme.band
                        Theme.bg
                    }
                    .ignoresSafeArea()
                )
                .refreshable { await store.refresh(force: true) }
                .onAppear {
                    if UserDefaults.standard.string(forKey: "anchor") == "drivers" {
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) {
                            proxy.scrollTo("drivers", anchor: .top)
                        }
                    }
                }
            }
            .navigationTitle("TAOindex")
            .navigationBarTitleDisplayMode(.inline)
            .brandBar()
            .sheet(item: $link) { SafariView(url: $0.url).ignoresSafeArea() }
        }
    }
}

private struct LoadingHero: View {
    let failed: Bool

    var body: some View {
        VStack(spacing: 14) {
            IndexGauge(value: 50, showNeedle: false)
                .frame(maxWidth: 280)
                .opacity(0.35)
            Text(failed ? "TAOindex could not be loaded. Check your connection and pull down to try again." : "Loading today's TAOindex")
                .font(AppFont.medium(16))
                .foregroundStyle(.white)
                .multilineTextAlignment(.center)
        }
        .padding(32)
        .frame(maxWidth: .infinity, minHeight: 420)
        .background(Theme.band)
    }
}

private struct Hero: View {
    let data: IndexData

    private var sentence: String {
        let v = data.score
        var s = "\(data.zoneName) at \(v)"
        if let y = data.yesterday, let w = data.week {
            s += ": \(Fmt.change(v - Int(y.rounded()))) from yesterday and \(Fmt.change(v - Int(w.rounded()))) from a week ago."
        } else if let y = data.yesterday {
            s += ": \(Fmt.change(v - Int(y.rounded()))) from yesterday."
        } else {
            s += "."
        }
        return s
    }

    private var updated: String {
        var s = "Updated \(Fmt.long(data.date))"
        if let g = Fmt.date(data.generated) { s += " at \(Fmt.hhmm(g)) UTC" }
        s += "."
        if let n = Fmt.date(data.nextUpdate) { s += " Next update \(Fmt.short(n)) at \(Fmt.hhmm(n)) UTC." }
        return s
    }

    var body: some View {
        VStack(spacing: 6) {
            Text("The fear and greed index for Bittensor")
                .font(AppFont.medium(15, .subheadline))
                .foregroundStyle(Theme.bandMuted)
            IndexGauge(value: data.value)
                .frame(maxWidth: 300)
                .padding(.top, 14)
            Text("\(data.score)")
                .font(AppFont.display(64, .largeTitle))
                .foregroundStyle(.white)
                .padding(.top, 4)
            Text(data.zoneName)
                .font(AppFont.bold(20, .title3))
                .foregroundStyle(IndexScale.labelOnBand(data.value))
            Text(sentence)
                .font(AppFont.text(16))
                .foregroundStyle(.white.opacity(0.92))
                .multilineTextAlignment(.center)
                .padding(.top, 10)
            Text(updated)
                .font(AppFont.text(13, .footnote))
                .foregroundStyle(Theme.bandMuted)
                .multilineTextAlignment(.center)
                .padding(.top, 4)
        }
        .padding(.horizontal, 24)
        .padding(.top, 12)
        .padding(.bottom, 28)
        .frame(maxWidth: .infinity)
        .background(Theme.band)
        .accessibilityElement(children: .combine)
    }
}

private struct DayPoint: Identifiable {
    let day: Date
    let value: Double
    var id: Date { day }
}

private struct HistoryCard: View {
    let points: [HistoryPoint]
    @State private var selected: Date?

    private var days: [DayPoint] {
        points.compactMap { p in Fmt.date(p.date).map { DayPoint(day: $0, value: p.value) } }
    }

    private var picked: DayPoint? {
        guard let s = selected else { return nil }
        return days.min { abs($0.day.timeIntervalSince(s)) < abs($1.day.timeIntervalSince(s)) }
    }

    var body: some View {
        Card(title: "Last \(points.count) days") {
            Text(picked.map { "\(Fmt.long($0.day)): \(Int($0.value.rounded())), \(IndexScale.zone($0.value))" } ?? "Touch the chart to see a day.")
                .font(AppFont.medium(14, .subheadline))
                .foregroundStyle(Theme.muted)
            Chart {
                ForEach(days) { p in
                    LineMark(x: .value("Day", p.day), y: .value("TAOindex", p.value))
                        .foregroundStyle(Theme.muted.opacity(0.55))
                        .lineStyle(StrokeStyle(lineWidth: 2))
                        .interpolationMethod(.monotone)
                }
                ForEach(days) { p in
                    PointMark(x: .value("Day", p.day), y: .value("TAOindex", p.value))
                        .symbol {
                            Circle()
                                .fill(IndexScale.color(p.value))
                                .overlay(Circle().strokeBorder(Theme.ink.opacity(0.25), lineWidth: 1))
                                .frame(width: 7, height: 7)
                        }
                }
                if let p = picked {
                    RuleMark(x: .value("Day", p.day))
                        .foregroundStyle(Theme.muted.opacity(0.5))
                    PointMark(x: .value("Day", p.day), y: .value("TAOindex", p.value))
                        .symbol {
                            Circle()
                                .fill(IndexScale.color(p.value))
                                .overlay(Circle().strokeBorder(Theme.ink, lineWidth: 2))
                                .frame(width: 13, height: 13)
                        }
                }
            }
            .chartYScale(domain: 0...100)
            .chartYAxis {
                AxisMarks(position: .leading, values: [0, 25, 50, 75, 100]) { _ in
                    AxisGridLine().foregroundStyle(Theme.line)
                    AxisValueLabel().font(AppFont.text(12, .caption)).foregroundStyle(Theme.muted)
                }
            }
            .chartXAxis {
                AxisMarks(values: .stride(by: .month)) { _ in
                    AxisGridLine().foregroundStyle(Theme.line)
                    AxisValueLabel(format: .dateTime.month(.abbreviated)).font(AppFont.text(12, .caption)).foregroundStyle(Theme.muted)
                }
            }
            .chartXSelection(value: $selected)
            .frame(height: 210)
            .accessibilityLabel("TAOindex over the last \(points.count) days")
            .accessibilityValue(days.last.map { "Latest \(Int($0.value.rounded()))" } ?? "")
        }
    }
}

private struct GroupsCard: View {
    let data: IndexData

    private var reading: String? {
        let scored = data.groups.filter { $0.s != nil }
        guard let low = scored.min(by: { ($0.s ?? 0) < ($1.s ?? 0) }), let ls = low.s else { return nil }
        var s = ls < 50
            ? "\(low.name) (\(Fmt.score(ls))) is pulling TAOindex down the most."
            : "Every group is at 50 or above; \(low.name) (\(Fmt.score(ls))) is the lowest."
        let rest = data.components.filter { $0.g != "climate" && $0.s != nil }
        let weight = rest.reduce(0.0) { $0 + ($1.wUsed ?? $1.w) }
        if weight > 0 {
            let without = rest.reduce(0.0) { $0 + ($1.wUsed ?? $1.w) * ($1.s ?? 0) } / weight
            s += " Without the crypto climate, TAOindex would be \(Int(without.rounded()))."
        }
        return s
    }

    var body: some View {
        Card(title: "Four groups") {
            ForEach(data.groups) { g in
                VStack(alignment: .leading, spacing: 6) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(g.name).font(AppFont.bold(16))
                        Text("\(Int(g.w.rounded()))%").font(AppFont.text(14, .subheadline)).foregroundStyle(Theme.muted)
                        Spacer()
                        Text(Fmt.score(g.s)).font(AppFont.display(20, .title3))
                    }
                    .foregroundStyle(Theme.ink)
                    ScoreBar(score: g.s)
                }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("\(g.name), weight \(Int(g.w.rounded())) percent, score \(Fmt.score(g.s))")
            }
            if let r = reading {
                Text(r)
                    .font(AppFont.text(15))
                    .foregroundStyle(Theme.ink)
                    .padding(.top, 4)
            }
        }
    }
}

private struct DriversCard: View {
    let data: IndexData
    @Binding var link: WebLink?

    private func note(_ c: IndexComponent) -> String {
        switch c.status {
        case "missing": return " No usable reading today, so it does not count."
        case "building": return " Still building history (\(c.days ?? 0) days), so it counts \(Fmt.score(c.wUsed))% for now."
        default: return ""
        }
    }

    var body: some View {
        Card(title: "What moves TAOindex") {
            Text("Ten inputs in four groups: the crypto market as a whole, TAO's own market, the Bittensor network and social signals.")
                .font(AppFont.text(15))
                .foregroundStyle(Theme.muted)
            ForEach(data.groups) { g in
                VStack(alignment: .leading, spacing: 12) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(g.name).font(AppFont.display(17, .headline))
                        Spacer()
                        Text(Fmt.score(g.s)).font(AppFont.display(17, .headline))
                    }
                    .foregroundStyle(Theme.ink)
                    .padding(.top, 8)
                    ForEach(data.components.filter { $0.g == g.k }) { c in
                        VStack(alignment: .leading, spacing: 5) {
                            HStack(alignment: .firstTextBaseline) {
                                Text(c.name).font(AppFont.bold(15))
                                Text("\(Int(c.w.rounded()))%").font(AppFont.text(13, .footnote)).foregroundStyle(Theme.muted)
                                Spacer()
                                Text(Fmt.score(c.s)).font(AppFont.bold(15))
                            }
                            .foregroundStyle(Theme.ink)
                            ScoreBar(score: c.s)
                            Group {
                                if let r = c.reading, c.s != nil {
                                    Text("Today: \(r). ").font(AppFont.bold(13, .footnote)) + Text((c.src ?? "") + "." + note(c))
                                } else {
                                    Text((c.src ?? "") + "." + note(c))
                                }
                            }
                            .font(AppFont.text(13, .footnote))
                            .foregroundStyle(Theme.muted)
                            if let credit = c.credit, let l = WebLink(c.link) {
                                Button(credit) { link = l }
                                    .font(AppFont.bold(13, .footnote))
                                    .foregroundStyle(Theme.acc)
                                    .buttonStyle(.plain)
                            }
                        }
                    }
                }
                if g.id != data.groups.last?.id { Divider().overlay(Theme.line) }
            }
        }
    }
}

private struct ZonesCard: View {
    var body: some View {
        Card(title: "Reading the index") {
            ForEach(IndexScale.zones.indices, id: \.self) { i in
                let z = IndexScale.zones[i]
                HStack(spacing: 12) {
                    Text("\(z.lo)–\(z.hi)")
                        .font(AppFont.bold(15))
                        .monospacedDigit()
                        .frame(width: 64, alignment: .leading)
                    RoundedRectangle(cornerRadius: 4)
                        .fill(IndexScale.zoneColor(z))
                        .overlay(RoundedRectangle(cornerRadius: 4).strokeBorder(Theme.ink.opacity(0.2)))
                        .frame(width: 16, height: 16)
                    Text(z.name).font(AppFont.text(15))
                }
                .foregroundStyle(Theme.ink)
                .accessibilityElement(children: .combine)
            }
            Text("A sentiment gauge, not a buy or sell signal. Not investment advice.")
                .font(AppFont.text(14, .subheadline))
                .foregroundStyle(Theme.muted)
        }
    }
}

private struct MethodCard: View {
    var body: some View {
        Card(title: "How it is calculated") {
            VStack(alignment: .leading, spacing: 10) {
                Text("Each input is collected once a day, just after midnight UTC, from free, public sources.")
                Text("Inputs that are already on a 0 to 100 scale, such as the crypto Fear & Greed Index and the share of subnets that are rising, are used as they are. The rest are scored 0 to 100 by where today's reading sits among their own last 365 days. An input with under 60 days of history counts for less, and one with under 14 days does not count yet.")
                Text("The scores are combined with fixed weights: 35% crypto climate, 30% TAO market, 25% Bittensor network and 10% social.")
                Text("The daily value is worked out at 00:20 UTC and never changed afterwards.")
            }
            .font(AppFont.text(15))
            .foregroundStyle(Theme.ink)
        }
    }
}
