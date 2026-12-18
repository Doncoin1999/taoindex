import Foundation

enum Feed: String, CaseIterable {
    case index, news, xTop = "x_top", revenue, calendar, app

    var url: URL { URL(string: "https://taoindex.app/data/\(rawValue).json")! }
}

enum API {
    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.keyDecodingStrategy = .convertFromSnakeCase
        return d
    }()

    private static let session: URLSession = {
        let c = URLSessionConfiguration.default
        c.timeoutIntervalForRequest = 20
        c.requestCachePolicy = .reloadIgnoringLocalCacheData
        c.urlCache = nil
        return URLSession(configuration: c)
    }()

    private static var cacheDir: URL {
        FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0]
    }

    private static func cacheFile(_ feed: Feed) -> URL {
        cacheDir.appendingPathComponent("taoindex-\(feed.rawValue).json")
    }

    /// Downloads a feed, checks that it decodes, and keeps a copy for offline use.
    static func fetch<T: Decodable>(_ feed: Feed, as type: T.Type) async throws -> T {
        var request = URLRequest(url: feed.url)
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        let (data, response) = try await session.data(for: request)
        if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
            throw URLError(.badServerResponse)
        }
        let value = try decoder.decode(T.self, from: data)
        try? data.write(to: cacheFile(feed), options: .atomic)
        return value
    }

    /// The last copy that downloaded and decoded, if any.
    static func cached<T: Decodable>(_ feed: Feed, as type: T.Type) -> T? {
        guard let data = try? Data(contentsOf: cacheFile(feed)) else { return nil }
        return try? decoder.decode(T.self, from: data)
    }
}
