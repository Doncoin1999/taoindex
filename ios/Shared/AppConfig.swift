import Foundation

/// Settings the app reads from https://taoindex.app/data/app.json on every start.
/// Change that file to require an update or to turn sponsor slots on, without a new app version.
struct AppConfig: Codable, Equatable {
    let minVersion: String?
    let updateMessage: String?
    let storeUrl: String?
    let ads: Bool?
    let sponsors: [Sponsor]?

    /// True when this build is older than min_version.
    func requiresUpdate(current: String) -> Bool {
        guard let min = minVersion, !min.isEmpty else { return false }
        return AppConfig.compare(current, min) < 0
    }

    /// Sponsors for one place in the app, only when ads are on and within their dates.
    func sponsors(for placement: String, now: Date = Date()) -> [Sponsor] {
        guard ads == true else { return [] }
        return (sponsors ?? []).filter { s in
            guard s.placement == placement else { return false }
            if let from = Fmt.date(s.from), now < from.addingTimeInterval(-12 * 3600) { return false }
            if let until = Fmt.date(s.until), now > until.addingTimeInterval(12 * 3600) { return false }
            return true
        }
    }

    static func compare(_ a: String, _ b: String) -> Int {
        let x = a.split(separator: ".").map { Int($0) ?? 0 }
        let y = b.split(separator: ".").map { Int($0) ?? 0 }
        for i in 0..<max(x.count, y.count) {
            let p = i < x.count ? x[i] : 0, q = i < y.count ? y[i] : 0
            if p != q { return p < q ? -1 : 1 }
        }
        return 0
    }

    static var currentVersion: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
    }
}

/// A paid sponsor slot. Shown as plain text and a link: no tracking, no counting of views.
struct Sponsor: Codable, Equatable, Identifiable {
    let id: String
    let placement: String   // "index", "news" or "revenue"
    let name: String        // the sponsor, shown as "Sponsored by …"
    let title: String
    let text: String?
    let url: String
    let cta: String?        // button text, such as "Visit site"
    let from: String?       // first day, YYYY-MM-DD
    let until: String?      // last day, YYYY-MM-DD
}
