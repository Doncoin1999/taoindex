import Foundation

// The static JSON files that taoindex.app publishes. Field names are snake_case in JSON
// and read with .convertFromSnakeCase. Anything that may be missing is optional.

struct IndexData: Codable, Equatable {
    let generated: String
    let date: String
    let nextUpdate: String?
    let method: String?
    let value: Double
    let zone: String?
    let yesterday: Double?
    let week: Double?
    let coverage: Double?
    let groups: [IndexGroup]
    let components: [IndexComponent]
    let history: [HistoryPoint]

    var score: Int { Int(value.rounded()) }
    var zoneName: String { zone ?? IndexScale.zone(value) }
}

struct IndexGroup: Codable, Equatable, Identifiable {
    let k: String
    let name: String
    let w: Double
    let wUsed: Double?
    let s: Double?
    var id: String { k }
}

struct IndexComponent: Codable, Equatable, Identifiable {
    let key: String
    let g: String
    let name: String
    let w: Double
    let wUsed: Double?
    let s: Double?
    let days: Int?
    let reading: String?
    let readingDate: String?
    let status: String?
    let src: String?
    let credit: String?
    let link: String?
    var id: String { key }
}

struct HistoryPoint: Codable, Equatable, Identifiable {
    let date: String
    let value: Double
    let backfilled: Bool?
    var id: String { date }
}

struct NewsFeed: Codable, Equatable {
    let generated: String
    let items: [NewsItem]
}

struct NewsItem: Codable, Equatable, Identifiable {
    let id: String
    let date: String
    let cat: String?
    let src: String
    let url: String
    let title: String
    let sum: String?
    let sn: [Int]?
    let kind: String?
    let also: [AlsoReported]?
}

struct AlsoReported: Codable, Equatable, Hashable {
    let src: String
    let url: String
}

struct XTop: Codable, Equatable {
    let generated: String
    let windowHours: Int?
    let posts: [XPost]
}

struct XPost: Codable, Equatable, Identifiable {
    let rank: Int?
    let id: String
    let url: String
    let name: String
    let handle: String
    let text: String
    let createdAt: String?
    let views: Double?
    let viewsEstimated: Bool?
    let likes: Double?
    let reposts: Double?
    let replies: Double?
}

struct RevenueData: Codable, Equatable {
    let generated: String
    let asOf: String
    let total: RevenueTotal
    let emissions: Emissions?
    let history: [RevenueReading]
    let forecast: Forecast?
    let subnets: [SubnetRevenue]
    let categories: [RevenueCategory]?
    let sources: [NamedLink]?
}

struct RevenueTotal: Codable, Equatable {
    let runRate: Double
    let onchain: Double?
    let onchainShare: Double?
    let subnets: Int?
    let previous: PreviousReading?
    let changeVsPrevious: Double?
}

struct PreviousReading: Codable, Equatable {
    let date: String
    let runRate: Double
    let source: String?
}

struct Emissions: Codable, Equatable {
    let taoPerDay: Double?
    let taoUsd: Double?
    let priceSource: String?
    let annualValue: Double?
    let coverage: Double?
    let coverageOnchain: Double?
}

struct RevenueReading: Codable, Equatable, Identifiable {
    let date: String
    let runRate: Double
    let low: Double?
    let high: Double?
    let source: String?
    let url: String?
    let method: String?
    var id: String { date + (source ?? "") }
}

struct Forecast: Codable, Equatable {
    let available: Bool
    let method: String?
    let reason: String?
    let months: [ForecastMonth]?
    let in12Months: ForecastMonth?
    let next12MonthsRevenue: Range3?
}

struct ForecastMonth: Codable, Equatable, Identifiable {
    let date: String
    let low: Double
    let base: Double
    let high: Double
    var id: String { date }
}

struct Range3: Codable, Equatable {
    let low: Double
    let base: Double
    let high: Double
}

struct SubnetRevenue: Codable, Equatable, Identifiable {
    let netuid: Int?
    let name: String
    let category: String?
    let runRate: Double
    let share: Double?
    let basis: String?
    let basisDate: String?
    let confidence: String?
    let onchain: Double?
    let estimateRange: [Double]?
    let changeThirtyDays: Double?
    let note: String?
    let sources: [NamedLink]?
    var id: String { netuid.map { "sn\($0)" } ?? name }

    enum CodingKeys: String, CodingKey {
        case netuid, name, category, runRate, share, basis, basisDate, confidence, onchain, estimateRange, note, sources
        case changeThirtyDays = "change30d"
    }
}

struct RevenueCategory: Codable, Equatable, Identifiable {
    let name: String
    let runRate: Double
    let share: Double?
    var id: String { name }
}

struct NamedLink: Codable, Equatable, Hashable {
    let name: String
    let url: String?
    let date: String?
}

struct CalendarData: Codable, Equatable {
    let updated: String?
    let events: [CalendarEvent]
}

struct CalendarEvent: Codable, Equatable, Identifiable {
    let title: String
    let when: String?
    let approx: String?
    let kind: String?
    let note: String?
    let url: String?
    var id: String { title + (when ?? approx ?? "") }
}

// What the widget shows. Built from IndexData so the widget stores very little.
struct IndexSnapshot: Codable, Equatable {
    let value: Double
    let zone: String
    let yesterday: Double?
    let week: Double?
    let date: String
    let nextUpdate: String?
    let recent: [Double]

    init(_ d: IndexData) {
        value = d.value
        zone = d.zoneName
        yesterday = d.yesterday
        week = d.week
        date = d.date
        nextUpdate = d.nextUpdate
        recent = Array(d.history.suffix(30).map(\.value))
    }

    init(value: Double, zone: String, yesterday: Double?, week: Double?, date: String, nextUpdate: String?, recent: [Double]) {
        self.value = value
        self.zone = zone
        self.yesterday = yesterday
        self.week = week
        self.date = date
        self.nextUpdate = nextUpdate
        self.recent = recent
    }

    static let sample = IndexSnapshot(
        value: 20, zone: "Extreme fear", yesterday: 17, week: 18, date: "2026-12-18", nextUpdate: nil,
        recent: [41, 38, 36, 37, 33, 30, 31, 28, 27, 29, 26, 24, 25, 22, 21, 23, 19, 18, 20, 17, 16, 18, 15, 14, 16, 17, 16, 17, 17, 20]
    )

    var score: Int { Int(value.rounded()) }

    /// "Up 3 from yesterday" style line, or nil when there is no earlier reading.
    var dayLine: String? {
        guard let y = yesterday else { return nil }
        let c = Fmt.change(score - Int(y.rounded()))
        return c.prefix(1).uppercased() + c.dropFirst() + " from yesterday"
    }
}
