import Foundation

enum Fmt {
    private static let utc = TimeZone(identifier: "UTC")!

    private static func formatter(_ format: String) -> DateFormatter {
        let f = DateFormatter()
        f.locale = Locale(identifier: "en_US_POSIX")
        f.timeZone = utc
        f.dateFormat = format
        return f
    }

    private static let dayParser = formatter("yyyy-MM-dd")
    private static let longDay = formatter("MMM d, yyyy")
    private static let shortDay = formatter("MMM d")
    private static let monthYear = formatter("MMM yyyy")
    private static let clock = formatter("HH:mm")
    private static let iso: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f
    }()
    private static let isoFraction: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()

    /// Reads "2026-12-18" (as noon UTC, so the day never shifts) or a full ISO time.
    static func date(_ s: String?) -> Date? {
        guard let s, !s.isEmpty else { return nil }
        if s.count == 10, let d = dayParser.date(from: s) { return d.addingTimeInterval(12 * 3600) }
        return iso.date(from: s) ?? isoFraction.date(from: s)
    }

    static func long(_ d: Date) -> String { longDay.string(from: d) }
    static func short(_ d: Date) -> String { shortDay.string(from: d) }
    static func month(_ d: Date) -> String { monthYear.string(from: d) }
    static func hhmm(_ d: Date) -> String { clock.string(from: d) }

    static func long(_ s: String?) -> String { date(s).map(long) ?? "–" }
    static func short(_ s: String?) -> String { date(s).map(short) ?? "–" }

    static func ago(_ d: Date, now: Date = Date()) -> String {
        let s = now.timeIntervalSince(d)
        if s < 3600 { return "\(max(1, Int(s / 60)))m ago" }
        if s < 86400 { return "\(Int(s / 3600))h ago" }
        if s < 7 * 86400 { return "\(Int(s / 86400))d ago" }
        return short(d)
    }

    static func usd(_ value: Double?) -> String {
        guard let v = value, v.isFinite else { return "–" }
        let a = abs(v)
        if a >= 1e9 { return "$" + one(v / 1e9) + "B" }
        if a >= 1e8 { return "$\(Int((v / 1e6).rounded()))M" }
        if a >= 1e6 { return "$" + one(v / 1e6) + "M" }
        if a >= 1e3 { return "$\(Int((v / 1e3).rounded()))K" }
        return "$\(Int(v.rounded()))"
    }

    private static func one(_ x: Double) -> String {
        let r = (x * 10).rounded() / 10
        return r == r.rounded() ? String(Int(r)) : String(format: "%.1f", r)
    }

    static func pct(_ v: Double?, _ digits: Int = 0) -> String {
        guard let v, v.isFinite else { return "–" }
        return String(format: "%.\(digits)f%%", v * 100)
    }

    static func signed(_ v: Double?, _ digits: Int = 0) -> String {
        guard let v, v.isFinite else { return "–" }
        let sign = v > 0 ? "+" : (v < 0 ? "−" : "")
        return sign + String(format: "%.\(digits)f%%", abs(v * 100))
    }

    static func change(_ n: Int) -> String {
        n > 0 ? "up \(n)" : (n < 0 ? "down \(-n)" : "unchanged")
    }

    static func count(_ n: Double?) -> String {
        guard let n, n.isFinite else { return "–" }
        if n >= 1e6 { return one(n / 1e6) + "M" }
        if n >= 1e4 { return "\(Int((n / 1e3).rounded()))K" }
        let f = NumberFormatter()
        f.numberStyle = .decimal
        f.locale = Locale(identifier: "en_US")
        return f.string(from: NSNumber(value: Int(n.rounded()))) ?? "\(Int(n))"
    }

    static func score(_ s: Double?) -> String {
        guard let s, s.isFinite else { return "–" }
        return String(Int(s.rounded()))
    }
}
