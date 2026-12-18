import SafariServices
import SwiftUI

struct WebLink: Identifiable {
    let url: URL
    var id: String { url.absoluteString }

    init?(_ string: String?) {
        guard let s = string, let u = URL(string: s), u.scheme == "https" else { return nil }
        url = u
    }
}

/// Opens web pages inside the app, as Apple recommends for news links.
struct SafariView: UIViewControllerRepresentable {
    let url: URL

    func makeUIViewController(context: Context) -> SFSafariViewController {
        let vc = SFSafariViewController(url: url)
        vc.preferredControlTintColor = UIColor(hex: 0x0a4fe0)
        return vc
    }

    func updateUIViewController(_ vc: SFSafariViewController, context: Context) {}
}

struct Card<Content: View>: View {
    var title: String? = nil
    @ViewBuilder var content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            if let title {
                Text(title)
                    .font(AppFont.display(20, .title3))
                    .foregroundStyle(Theme.ink)
                    .accessibilityAddTraits(.isHeader)
            }
            content
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.panel, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Theme.line))
    }
}

/// A 0 to 100 score as a bar in the index colours.
struct ScoreBar: View {
    let score: Double?

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Theme.line)
                if let s = score {
                    Capsule()
                        .fill(IndexScale.color(s))
                        .overlay(Capsule().strokeBorder(Theme.ink.opacity(0.18), lineWidth: 1))
                        .frame(width: max(8, geo.size.width * CGFloat(min(100, max(0, s))) / 100))
                }
            }
        }
        .frame(height: 8)
        .accessibilityHidden(true)
    }
}

struct Tag: View {
    let text: String
    var strong = false

    var body: some View {
        Text(text)
            .font(AppFont.bold(12, .caption))
            .foregroundStyle(strong ? Color.white : Theme.acc)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(strong ? Theme.acc : Theme.accSoft, in: Capsule())
    }
}

struct FilterChip: View {
    let text: String
    let selected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(text)
                .font(AppFont.bold(14, .subheadline))
                .foregroundStyle(selected ? Color.white : Theme.ink)
                .padding(.horizontal, 14)
                .frame(minHeight: 36)
                .background(selected ? Theme.acc : Theme.panel, in: Capsule())
                .overlay(Capsule().strokeBorder(selected ? Theme.acc : Theme.line))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

struct Notice: View {
    let text: String

    var body: some View {
        Text(text)
            .font(AppFont.text(15))
            .foregroundStyle(Theme.muted)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(16)
    }
}

struct Disclaimer: View {
    var text = "Not investment advice."

    var body: some View {
        Text(text)
            .font(AppFont.medium(13, .footnote))
            .foregroundStyle(Theme.muted)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

extension View {
    /// The navy bar from taoindex.app, with white title text.
    func brandBar() -> some View {
        self
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(Theme.band, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
    }
}
