import SwiftUI
import WidgetKit

@MainActor
final class Store: ObservableObject {
    @Published var index: IndexData?
    @Published var news: NewsFeed?
    @Published var xTop: XTop?
    @Published var revenue: RevenueData?
    @Published var calendar: CalendarData?
    @Published var config: AppConfig?
    @Published var failed: Set<Feed> = []
    @Published var loading = false

    private var lastRefresh: Date?

    init() {
        index = API.cached(.index, as: IndexData.self)
        news = API.cached(.news, as: NewsFeed.self)
        xTop = API.cached(.xTop, as: XTop.self)
        revenue = API.cached(.revenue, as: RevenueData.self)
        calendar = API.cached(.calendar, as: CalendarData.self)
        config = API.cached(.app, as: AppConfig.self)
    }

    /// Downloads all files again. Without force, skips if the last refresh was under five minutes ago.
    func refresh(force: Bool = false) async {
        if loading { return }
        if !force, let last = lastRefresh, Date().timeIntervalSince(last) < 300 { return }
        loading = true
        defer { loading = false }

        async let i = try? API.fetch(.index, as: IndexData.self)
        async let n = try? API.fetch(.news, as: NewsFeed.self)
        async let x = try? API.fetch(.xTop, as: XTop.self)
        async let r = try? API.fetch(.revenue, as: RevenueData.self)
        async let c = try? API.fetch(.calendar, as: CalendarData.self)
        async let a = try? API.fetch(.app, as: AppConfig.self)
        let (newIndex, newNews, newX, newRevenue, newCalendar, newConfig) = await (i, n, x, r, c, a)

        var bad = Set<Feed>()
        if let v = newIndex {
            if v != index {
                index = v
                WidgetCenter.shared.reloadAllTimelines()
            }
        } else { bad.insert(.index) }
        if let v = newNews { if v != news { news = v } } else { bad.insert(.news) }
        if let v = newX { if v != xTop { xTop = v } } else { bad.insert(.xTop) }
        if let v = newRevenue { if v != revenue { revenue = v } } else { bad.insert(.revenue) }
        if let v = newCalendar { if v != calendar { calendar = v } } else { bad.insert(.calendar) }
        if let v = newConfig, v != config { config = v }
        // Screenshot check only: "-previewSponsor YES" shows a sample sponsor in every slot.
        if UserDefaults.standard.bool(forKey: "previewSponsor") {
            config = AppConfig(minVersion: nil, updateMessage: nil, storeUrl: nil, ads: true, sponsors: ["index", "news", "revenue"].map {
                Sponsor(id: "sample-\($0)", placement: $0, name: "Example Labs", title: "Sample sponsor slot",
                        text: "This is how a sponsor looks in the app.", url: "https://taoindex.app", cta: "Visit site", from: nil, until: nil)
            })
        }
        failed = bad
        lastRefresh = Date()
    }
}

/// Accounts on X the reader chose to hide, kept only on this iPhone.
enum HiddenAccounts {
    static let key = "hiddenXHandles"

    static func list(_ raw: String) -> [String] {
        raw.split(separator: ",").map { String($0) }.filter { !$0.isEmpty }
    }

    static func adding(_ handle: String, to raw: String) -> String {
        var l = list(raw)
        let h = handle.lowercased()
        if !l.contains(h) { l.append(h) }
        return l.joined(separator: ",")
    }

    static func removing(_ handle: String, from raw: String) -> String {
        list(raw).filter { $0 != handle.lowercased() }.joined(separator: ",")
    }
}

enum Contact {
    static let email = "support@taoindex.app"
    static let site = "https://taoindex.app"
    static let privacy = "https://taoindex.app/privacy.html"

    static func reportURL(for post: XPost) -> URL? {
        var c = URLComponents()
        c.scheme = "mailto"
        c.path = email
        c.queryItems = [
            URLQueryItem(name: "subject", value: "Report a post on TAOindex"),
            URLQueryItem(name: "body", value: "Post: \(post.url)\nAccount: @\(post.handle)\n\nWhat is wrong with it:\n")
        ]
        return c.url
    }
}
