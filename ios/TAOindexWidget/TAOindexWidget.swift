import SwiftUI
import WidgetKit

struct IndexEntry: TimelineEntry {
    let date: Date
    let snap: IndexSnapshot
}

struct IndexProvider: TimelineProvider {
    func placeholder(in context: Context) -> IndexEntry {
        IndexEntry(date: Date(), snap: .sample)
    }

    func getSnapshot(in context: Context, completion: @escaping (IndexEntry) -> Void) {
        if context.isPreview {
            completion(IndexEntry(date: Date(), snap: cachedSnapshot() ?? .sample))
            return
        }
        Task {
            let snap = await freshSnapshot() ?? cachedSnapshot() ?? .sample
            completion(IndexEntry(date: Date(), snap: snap))
        }
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<IndexEntry>) -> Void) {
        Task {
            let fresh = await freshSnapshot()
            let snap = fresh ?? cachedSnapshot() ?? .sample
            let now = Date()
            var next = now.addingTimeInterval(fresh == nil ? 30 * 60 : 6 * 3600)
            // The index is published once a day; ask again shortly after the next release.
            if fresh != nil, let n = Fmt.date(snap.nextUpdate) {
                let afterRelease = n.addingTimeInterval(15 * 60)
                if afterRelease > now.addingTimeInterval(10 * 60) { next = min(afterRelease, now.addingTimeInterval(12 * 3600)) }
            }
            completion(Timeline(entries: [IndexEntry(date: now, snap: snap)], policy: .after(next)))
        }
    }

    private func freshSnapshot() async -> IndexSnapshot? {
        guard let data = try? await API.fetch(.index, as: IndexData.self) else { return nil }
        return IndexSnapshot(data)
    }

    private func cachedSnapshot() -> IndexSnapshot? {
        API.cached(.index, as: IndexData.self).map(IndexSnapshot.init)
    }
}

struct IndexWidgetView: View {
    @Environment(\.widgetFamily) private var family
    let entry: IndexEntry

    var body: some View {
        switch family {
        case .systemMedium:
            MediumIndexView(snap: entry.snap)
                .containerBackground(Theme.band, for: .widget)
        case .accessoryCircular:
            CircularIndexView(snap: entry.snap)
                .containerBackground(.clear, for: .widget)
        case .accessoryRectangular:
            RectangularIndexView(snap: entry.snap)
                .containerBackground(.clear, for: .widget)
        case .accessoryInline:
            Text("TAOindex \(entry.snap.score), \(entry.snap.zone)")
                .containerBackground(.clear, for: .widget)
        default:
            SmallIndexView(snap: entry.snap)
                .containerBackground(Theme.band, for: .widget)
        }
    }
}

struct TAOindexWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "TAOindex", provider: IndexProvider()) { entry in
            IndexWidgetView(entry: entry)
        }
        .configurationDisplayName("TAOindex")
        .description("The fear and greed index for Bittensor, updated once a day.")
        .supportedFamilies([.systemSmall, .systemMedium, .accessoryCircular, .accessoryRectangular, .accessoryInline])
    }
}

@main
struct TAOindexWidgets: WidgetBundle {
    var body: some Widget {
        TAOindexWidget()
    }
}
