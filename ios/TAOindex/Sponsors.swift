import SwiftUI

/// Sponsor slots. Empty and invisible until app.json has "ads": true and a sponsor for this place.
struct SponsorSlot: View {
    @EnvironmentObject private var store: Store
    let placement: String
    @State private var link: WebLink?

    var body: some View {
        let list = store.config?.sponsors(for: placement) ?? []
        if !list.isEmpty {
            VStack(spacing: 12) {
                ForEach(list) { s in SponsorCard(sponsor: s, open: { link = $0 }) }
            }
            .sheet(item: $link) { SafariView(url: $0.url).ignoresSafeArea() }
        }
    }
}

struct SponsorCard: View {
    let sponsor: Sponsor
    let open: (WebLink) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Sponsored by \(sponsor.name)")
                .font(AppFont.medium(13, .footnote))
                .foregroundStyle(Theme.muted)
            Text(sponsor.title)
                .font(AppFont.displayBold(18, .headline))
                .foregroundStyle(Theme.ink)
            if let t = sponsor.text, !t.isEmpty {
                Text(t)
                    .font(AppFont.text(15))
                    .foregroundStyle(Theme.ink)
            }
            if let l = WebLink(sponsor.url) {
                Button { open(l) } label: {
                    Text(sponsor.cta ?? "Visit site")
                        .font(AppFont.bold(15))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 16)
                        .frame(minHeight: 40)
                        .background(Theme.acc, in: Capsule())
                }
                .buttonStyle(.borderless)
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Theme.accSoft.opacity(0.5), in: RoundedRectangle(cornerRadius: 14, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Theme.line))
        .accessibilityElement(children: .combine)
        .accessibilityLabel("Sponsored by \(sponsor.name). \(sponsor.title)")
    }
}

/// Shown instead of the app when this version is older than min_version in app.json.
struct UpdateRequiredScreen: View {
    let config: AppConfig?
    @Environment(\.openURL) private var openURL

    private var storeURL: URL? {
        if let s = config?.storeUrl, !s.isEmpty, let u = URL(string: s) { return u }
        return URL(string: "https://taoindex.app")
    }

    var body: some View {
        VStack(spacing: 18) {
            Spacer()
            IndexGauge(value: 62, showNeedle: false)
                .frame(maxWidth: 220)
            Text("Update TAOindex")
                .font(AppFont.display(32, .largeTitle))
                .foregroundStyle(.white)
            Text(config?.updateMessage ?? "A new version of TAOindex is ready. Update to keep using the app.")
                .font(AppFont.text(17))
                .foregroundStyle(Theme.bandMuted)
                .multilineTextAlignment(.center)
            Button {
                if let u = storeURL { openURL(u) }
            } label: {
                Text("Update in the App Store")
                    .font(AppFont.bold(17))
                    .foregroundStyle(Theme.band)
                    .frame(maxWidth: .infinity, minHeight: 52)
                    .background(Color.white, in: Capsule())
            }
            .buttonStyle(.plain)
            .padding(.top, 8)
            Text("You have version \(AppConfig.currentVersion).")
                .font(AppFont.text(14, .footnote))
                .foregroundStyle(Theme.bandMuted)
            Spacer()
        }
        .padding(28)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Theme.band.ignoresSafeArea())
    }
}
