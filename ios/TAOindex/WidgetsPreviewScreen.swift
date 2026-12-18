import SwiftUI

/// Shows the widgets inside the app. Only opened with the "-widgets YES" launch argument,
/// which the screenshot script uses for the App Store picture of the widgets.
struct WidgetsPreviewScreen: View {
    @EnvironmentObject private var store: Store

    private var snap: IndexSnapshot { store.index.map(IndexSnapshot.init) ?? .sample }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                Text("TAOindex on your Home Screen")
                    .font(AppFont.display(30, .largeTitle))
                    .foregroundStyle(.white)
                Text("Add the widget to see the day's index without opening the app. It updates once a day.")
                    .font(AppFont.text(17))
                    .foregroundStyle(Theme.bandMuted)
                HStack(spacing: 18) {
                    tile(SmallIndexView(snap: snap)).frame(width: 170, height: 170)
                    Spacer(minLength: 0)
                }
                tile(MediumIndexView(snap: snap)).frame(height: 170)
                Text("And on your Lock Screen")
                    .font(AppFont.display(24, .title))
                    .foregroundStyle(.white)
                    .padding(.top, 10)
                HStack(spacing: 14) {
                    CircularIndexView(snap: snap)
                        .frame(width: 72, height: 72)
                        .background(Color.white.opacity(0.12), in: Circle())
                    RectangularIndexView(snap: snap)
                        .padding(12)
                        .frame(width: 210, height: 80)
                        .background(Color.white.opacity(0.12), in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                }
                .foregroundStyle(.white)
                .environment(\.colorScheme, .dark)
            }
            .padding(24)
        }
        .background(
            LinearGradient(colors: [Color(hex: 0x13296a), Color(hex: 0x070f26)], startPoint: .top, endPoint: .bottom)
                .ignoresSafeArea()
        )
        .task { await store.refresh(force: true) }
    }

    private func tile<V: View>(_ v: V) -> some View {
        v.padding(16)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Theme.band, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 24, style: .continuous).strokeBorder(Color.white.opacity(0.12)))
    }
}
