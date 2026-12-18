import SwiftUI

struct MoreScreen: View {
    @EnvironmentObject private var store: Store
    @Environment(\.openURL) private var openURL
    @AppStorage(HiddenAccounts.key) private var hiddenRaw = ""
    @State private var link: WebLink?

    private var hidden: [String] { HiddenAccounts.list(hiddenRaw) }

    private var version: String {
        let v = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
        let b = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "1"
        return "Version \(v) (\(b))"
    }

    var body: some View {
        NavigationStack {
            List {
                Section("Coming up") {
                    CalendarRows(index: store.index, calendar: store.calendar)
                }
                Section("About TAOindex") {
                    Text("A free, independent app for the Bittensor network: the fear and greed index, the day's news, the most-viewed posts on X, subnet revenue and a network calendar.")
                    Text("TAOindex is independent and not affiliated with the Opentensor Foundation. Nothing here is investment advice.")
                    Button("Open taoindex.app") { if let l = WebLink(Contact.site) { link = l } }
                        .foregroundStyle(Theme.acc)
                }
                Section("Privacy") {
                    Text("No account, no tracking and no ads that follow you. The app downloads the same public data files as taoindex.app. Accounts you hide are saved only on this iPhone.")
                    Button("Privacy policy") { if let l = WebLink(Contact.privacy) { link = l } }
                        .foregroundStyle(Theme.acc)
                }
                Section("Hidden accounts on X") {
                    if hidden.isEmpty {
                        Text("You have not hidden any accounts. Use the menu on a post to hide one.")
                            .foregroundStyle(Theme.muted)
                    } else {
                        ForEach(hidden, id: \.self) { h in
                            HStack {
                                Text("@\(h)")
                                Spacer()
                                Button("Show again") { hiddenRaw = HiddenAccounts.removing(h, from: hiddenRaw) }
                                    .buttonStyle(.borderless)
                                    .foregroundStyle(Theme.acc)
                            }
                        }
                    }
                }
                Section("Sources") {
                    ForEach(Self.sources, id: \.self) { Text($0) }
                }
                Section("Contact") {
                    Button(Contact.email) {
                        if let u = URL(string: "mailto:\(Contact.email)") { openURL(u) }
                    }
                    .foregroundStyle(Theme.acc)
                    Text("Write to report a post, an error in the figures, or anything else.")
                        .foregroundStyle(Theme.muted)
                }
                Section {
                    Text(version).foregroundStyle(Theme.muted)
                }
            }
            .font(AppFont.text(15))
            .foregroundStyle(Theme.ink)
            .scrollContentBackground(.hidden)
            .background(Theme.bg)
            .refreshable { await store.refresh(force: true) }
            .navigationTitle("More")
            .brandBar()
            .sheet(item: $link) { SafariView(url: $0.url).ignoresSafeArea() }
        }
    }

    static let sources = [
        "News feeds from crypto media, research desks and subnet blogs",
        "Release notes from the Bittensor and subnet code repositories",
        "Bittensor chain data: stake, flows, emissions and subnet prices (TaoMarketCap API)",
        "Prices and trading volume for TAO and Bitcoin from CoinGecko, and funding rates on the TAO perpetual at Hyperliquid",
        "Subnet revenue: team dashboards, the SubConnect Revenue Index, taopill.ai, and buybacks and Gamma payments on the Bittensor chain",
        "The Alternative.me Crypto Fear & Greed Index",
        "Stock market volatility (VIX, from Cboe) and Bitcoin options volatility (DVOL, from Deribit)",
        "X posts found through Desearch, a Bittensor search subnet"
    ]
}

private struct CalendarRows: View {
    let index: IndexData?
    let calendar: CalendarData?

    private struct Row: Identifiable {
        let id: String
        let title: String
        let when: String
        let kind: String?
        let note: String?
        let sort: Date
    }

    private var rows: [Row] {
        var out: [Row] = []
        let now = Date()
        if let n = Fmt.date(index?.nextUpdate) {
            out.append(Row(id: "daily", title: "Daily TAOindex", when: "\(Fmt.short(n)) at \(Fmt.hhmm(n)) UTC", kind: "TAOindex", note: "A new value every day just after midnight UTC.", sort: n))
        }
        for e in calendar?.events ?? [] {
            if let d = Fmt.date(e.when) {
                if d < now.addingTimeInterval(-3 * 86400) { continue }
                out.append(Row(id: e.id, title: e.title, when: "\(Fmt.long(d)) at \(Fmt.hhmm(d)) UTC", kind: e.kind, note: e.note, sort: d))
            } else if let a = e.approx {
                out.append(Row(id: e.id, title: e.title, when: a, kind: e.kind, note: e.note, sort: .distantFuture))
            }
        }
        return out.sorted { $0.sort < $1.sort }
    }

    var body: some View {
        if rows.isEmpty {
            Text("Nothing scheduled right now.").foregroundStyle(Theme.muted)
        } else {
            ForEach(rows) { r in
                VStack(alignment: .leading, spacing: 4) {
                    HStack(alignment: .firstTextBaseline) {
                        Text(r.when).font(AppFont.bold(13, .footnote)).foregroundStyle(Theme.acc)
                        Spacer()
                        if let k = r.kind { Text(k).font(AppFont.text(13, .footnote)).foregroundStyle(Theme.muted) }
                    }
                    Text(r.title).font(AppFont.bold(16))
                    if let n = r.note, !n.isEmpty {
                        Text(n).font(AppFont.text(14, .subheadline)).foregroundStyle(Theme.muted)
                    }
                }
                .padding(.vertical, 2)
                .accessibilityElement(children: .combine)
            }
        }
    }
}
