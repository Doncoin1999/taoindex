import SwiftUI

struct NewsScreen: View {
    @EnvironmentObject private var store: Store
    @State private var category = "All"
    @State private var link: WebLink?

    private static let order = ["Protocol", "Subnets", "Markets", "Ecosystem", "Research"]

    private var items: [NewsItem] { store.news?.items ?? [] }

    private var categories: [String] {
        let present = Set(items.compactMap(\.cat))
        return ["All"] + Self.order.filter(present.contains)
    }

    private var shown: [NewsItem] {
        category == "All" ? items : items.filter { $0.cat == category }
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Text("The latest from across Bittensor, with a link to each full story. Checked every two hours.")
                        .font(AppFont.text(15))
                        .foregroundStyle(Theme.muted)
                        .listRowSeparator(.hidden)
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            ForEach(categories, id: \.self) { c in
                                FilterChip(text: c, selected: c == category) { category = c }
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.vertical, 2)
                    }
                    .listRowInsets(EdgeInsets())
                    .listRowSeparator(.hidden)
                }
                .listRowBackground(Theme.bg)

                if shown.isEmpty {
                    Notice(text: store.news == nil
                           ? (store.failed.contains(.news) ? "News could not be loaded. Pull down to try again." : "Loading news")
                           : "No stories in this category right now.")
                        .listRowBackground(Theme.bg)
                        .listRowInsets(EdgeInsets())
                } else {
                    ForEach(Array(shown.enumerated()), id: \.element.id) { i, item in
                        NewsRow(item: item, open: { link = $0 })
                            .listRowBackground(Theme.panel)
                        if i == 2 {
                            ForEach(store.config?.sponsors(for: "news") ?? []) { s in
                                SponsorCard(sponsor: s, open: { link = $0 })
                                    .listRowBackground(Theme.bg)
                                    .listRowSeparator(.hidden)
                            }
                        }
                    }
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .background(Theme.bg)
            .refreshable { await store.refresh(force: true) }
            .navigationTitle("News")
            .brandBar()
            .sheet(item: $link) { SafariView(url: $0.url).ignoresSafeArea() }
        }
    }
}

private struct NewsRow: View {
    let item: NewsItem
    let open: (WebLink) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            Button {
                if let l = WebLink(item.url) { open(l) }
            } label: {
                VStack(alignment: .leading, spacing: 7) {
                    HStack(spacing: 8) {
                        if let c = item.cat { Tag(text: c) }
                        Text(item.src)
                            .font(AppFont.medium(13, .footnote))
                            .foregroundStyle(Theme.muted)
                            .lineLimit(1)
                        Spacer(minLength: 4)
                        if let d = Fmt.date(item.date) {
                            Text(Fmt.ago(d))
                                .font(AppFont.text(13, .footnote))
                                .foregroundStyle(Theme.muted)
                        }
                    }
                    Text(item.title)
                        .font(AppFont.displayBold(17, .headline))
                        .foregroundStyle(Theme.ink)
                        .multilineTextAlignment(.leading)
                    if let s = item.sum, !s.isEmpty {
                        Text(s)
                            .font(AppFont.text(15))
                            .foregroundStyle(Theme.muted)
                            .lineLimit(3)
                            .multilineTextAlignment(.leading)
                    }
                    if let sn = item.sn, !sn.isEmpty {
                        HStack(spacing: 6) {
                            ForEach(sn, id: \.self) { Tag(text: "SN\($0)") }
                        }
                    }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityHint("Opens the full story")

            if let also = item.also, !also.isEmpty {
                HStack(spacing: 4) {
                    Text("Also reported by")
                        .foregroundStyle(Theme.muted)
                    ForEach(also, id: \.self) { a in
                        Button(a.src) { if let l = WebLink(a.url) { open(l) } }
                            .buttonStyle(.borderless)
                            .foregroundStyle(Theme.acc)
                    }
                }
                .font(AppFont.medium(13, .footnote))
            }
        }
        .padding(.vertical, 8)
    }
}
