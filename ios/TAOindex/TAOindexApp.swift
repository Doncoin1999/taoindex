import SwiftUI

@main
struct TAOindexApp: App {
    @StateObject private var store = Store()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(store)
        }
    }
}

enum AppTab: String {
    case index, news, x, revenue, more
}

struct ContentView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.scenePhase) private var phase
    // Launch arguments such as "-tab news" pick the first tab; the screenshot script uses them.
    @State private var tab = AppTab(rawValue: UserDefaults.standard.string(forKey: "tab") ?? "") ?? .index
    private let widgetPreview = UserDefaults.standard.bool(forKey: "widgets")

    var body: some View {
        Group {
            if widgetPreview {
                WidgetsPreviewScreen()
            } else {
                TabView(selection: $tab) {
                    IndexScreen()
                        .tabItem { Label("TAOindex", systemImage: "gauge.with.dots.needle.33percent") }
                        .tag(AppTab.index)
                    NewsScreen()
                        .tabItem { Label("News", systemImage: "newspaper") }
                        .tag(AppTab.news)
                    XScreen()
                        .tabItem { Label("On X", systemImage: "text.bubble") }
                        .tag(AppTab.x)
                    RevenueScreen()
                        .tabItem { Label("TAOrevenues", systemImage: "chart.line.uptrend.xyaxis") }
                        .tag(AppTab.revenue)
                    MoreScreen()
                        .tabItem { Label("More", systemImage: "ellipsis.circle") }
                        .tag(AppTab.more)
                }
            }
        }
        .task { await store.refresh(force: true) }
        .onChange(of: phase) { _, newPhase in
            if newPhase == .active { Task { await store.refresh() } }
        }
    }
}
