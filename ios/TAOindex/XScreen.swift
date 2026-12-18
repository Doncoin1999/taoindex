import SwiftUI

struct XScreen: View {
    @EnvironmentObject private var store: Store
    @Environment(\.openURL) private var openURL
    @AppStorage(HiddenAccounts.key) private var hiddenRaw = ""

    private var hidden: [String] { HiddenAccounts.list(hiddenRaw) }

    private var posts: [XPost] {
        (store.xTop?.posts ?? []).filter { !hidden.contains($0.handle.lowercased()) }
    }

    private var hiddenCount: Int { (store.xTop?.posts.count ?? 0) - posts.count }

    private var lead: String {
        var s = "The most-viewed Bittensor posts on X in the last \(store.xTop?.windowHours ?? 24) hours."
        if let g = Fmt.date(store.xTop?.generated) { s += " Updated \(Fmt.short(g)) at \(Fmt.hhmm(g)) UTC." }
        return s
    }

    var body: some View {
        NavigationStack {
            List {
                Text(lead)
                    .font(AppFont.text(15))
                    .foregroundStyle(Theme.muted)
                    .listRowBackground(Theme.bg)
                    .listRowSeparator(.hidden)

                if posts.isEmpty {
                    Notice(text: store.xTop == nil
                           ? (store.failed.contains(.xTop) ? "Posts could not be loaded. Pull down to try again." : "Loading posts")
                           : "No posts to show.")
                        .listRowBackground(Theme.bg)
                        .listRowInsets(EdgeInsets())
                }
                ForEach(posts) { post in
                    PostRow(post: post,
                            open: { if let u = URL(string: post.url) { openURL(u) } },
                            hide: { hiddenRaw = HiddenAccounts.adding(post.handle, to: hiddenRaw) },
                            report: { if let u = Contact.reportURL(for: post) { openURL(u) } })
                        .listRowBackground(Theme.panel)
                }

                Text(hiddenCount > 0
                     ? "\(hiddenCount) \(hiddenCount == 1 ? "post is" : "posts are") hidden because you hid the account. You can show them again under More."
                     : "Posts are public posts on X, picked by views. Use the menu on a post to hide an account or report a post.")
                    .font(AppFont.text(13, .footnote))
                    .foregroundStyle(Theme.muted)
                    .listRowBackground(Theme.bg)
                    .listRowSeparator(.hidden)
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .background(Theme.bg)
            .refreshable { await store.refresh(force: true) }
            .navigationTitle("On X")
            .brandBar()
        }
    }
}

private struct PostRow: View {
    let post: XPost
    let open: () -> Void
    let hide: () -> Void
    let report: () -> Void

    private var initial: String {
        let letters = post.name.unicodeScalars.filter { CharacterSet.letters.contains($0) }
        return letters.first.map { String($0).uppercased() } ?? "X"
    }

    private var stats: String {
        var parts: [String] = []
        if let v = post.views { parts.append((post.viewsEstimated == true ? "about " : "") + Fmt.count(v) + " views") }
        if let l = post.likes { parts.append(Fmt.count(l) + " likes") }
        if let r = post.reposts { parts.append(Fmt.count(r) + " reposts") }
        return parts.joined(separator: ", ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .center, spacing: 10) {
                Text(initial)
                    .font(AppFont.display(17, .headline))
                    .foregroundStyle(Theme.acc)
                    .frame(width: 40, height: 40)
                    .background(Theme.accSoft, in: Circle())
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 1) {
                    Text(post.name)
                        .font(AppFont.bold(15))
                        .foregroundStyle(Theme.ink)
                        .lineLimit(1)
                    Text("@\(post.handle)")
                        .font(AppFont.text(14, .subheadline))
                        .foregroundStyle(Theme.muted)
                        .lineLimit(1)
                }
                Spacer(minLength: 4)
                Menu {
                    Button(action: open) { Label("Open on X", systemImage: "arrow.up.right.square") }
                    Button(action: hide) { Label("Hide posts from @\(post.handle)", systemImage: "eye.slash") }
                    Button(role: .destructive, action: report) { Label("Report this post", systemImage: "flag") }
                } label: {
                    Image(systemName: "ellipsis")
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundStyle(Theme.muted)
                        .frame(width: 44, height: 44)
                        .contentShape(Rectangle())
                }
                .accessibilityLabel("More for this post")
            }
            Text(post.text)
                .font(AppFont.text(16))
                .foregroundStyle(Theme.ink)
                .fixedSize(horizontal: false, vertical: true)
            HStack {
                Text(stats)
                if let d = Fmt.date(post.createdAt) {
                    Spacer(minLength: 6)
                    Text(Fmt.ago(d))
                }
            }
            .font(AppFont.text(13, .footnote))
            .foregroundStyle(Theme.muted)
            Button(action: open) {
                Text("Open on X")
                    .font(AppFont.bold(14, .subheadline))
                    .foregroundStyle(Theme.acc)
                    .frame(minHeight: 36)
            }
            .buttonStyle(.borderless)
        }
        .padding(.vertical, 8)
    }
}
