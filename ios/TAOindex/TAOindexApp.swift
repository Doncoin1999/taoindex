import SwiftUI
import UIKit

@main
struct TAOindexApp: App {
    @StateObject private var store = Store()

    init() {
        // Navy bars with white titles in Red Hat Display, as on taoindex.app.
        let bar = UINavigationBarAppearance()
        bar.configureWithOpaqueBackground()
        bar.backgroundColor = UIColor(hex: 0x0b1f4b)
        bar.shadowColor = .clear
        let title = UIFont(name: "RedHatDisplay-ExtraBold", size: 18) ?? .boldSystemFont(ofSize: 18)
        let large = UIFont(name: "RedHatDisplay-ExtraBold", size: 34) ?? .boldSystemFont(ofSize: 34)
        bar.titleTextAttributes = [.foregroundColor: UIColor.white, .font: UIFontMetrics(forTextStyle: .headline).scaledFont(for: title)]
        bar.largeTitleTextAttributes = [.foregroundColor: UIColor.white, .font: UIFontMetrics(forTextStyle: .largeTitle).scaledFont(for: large)]
        let nav = UINavigationBar.appearance()
        nav.standardAppearance = bar
        nav.scrollEdgeAppearance = bar
        nav.compactAppearance = bar
        nav.compactScrollEdgeAppearance = bar
        nav.tintColor = .white
    }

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

    private var mustUpdate: Bool {
        store.config?.requiresUpdate(current: AppConfig.currentVersion) == true
            || UserDefaults.standard.bool(forKey: "previewUpdate")
    }

    var body: some View {
        Group {
            if mustUpdate {
                UpdateRequiredScreen(config: store.config)
            } else if widgetPreview {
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
