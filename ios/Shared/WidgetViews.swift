import SwiftUI
#if WIDGET_EXTENSION
import WidgetKit
#endif

// Widget layouts, shared with the app so it can show them in its own preview.
// The widget extension adds the navy container background; the app draws its own.

struct SmallIndexView: View {
    let snap: IndexSnapshot

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Text("TAOindex")
                    .font(AppFont.fixedBold(13))
                    .foregroundStyle(Theme.bandMuted)
                Spacer()
            }
            IndexGauge(value: snap.value)
                .padding(.horizontal, 4)
                .padding(.top, 8)
            Text("\(snap.score)")
                .font(AppFont.fixedDisplay(32))
                .foregroundStyle(.white)
                .padding(.top, 2)
            Text(snap.zone)
                .font(AppFont.fixedBold(13))
                .foregroundStyle(IndexScale.labelOnBand(snap.value))
                .lineLimit(1)
                .minimumScaleFactor(0.8)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("TAOindex \(snap.score), \(snap.zone)")
    }
}

struct MediumIndexView: View {
    let snap: IndexSnapshot

    private var weekLine: String? {
        guard let w = snap.week else { return nil }
        let c = Fmt.change(snap.score - Int(w.rounded()))
        return c.prefix(1).uppercased() + c.dropFirst() + " from a week ago"
    }

    var body: some View {
        HStack(alignment: .center, spacing: 16) {
            VStack(spacing: 0) {
                IndexGauge(value: snap.value)
                Text("\(snap.score)")
                    .font(AppFont.fixedDisplay(34))
                    .foregroundStyle(.white)
                    .padding(.top, 2)
                Text(snap.zone)
                    .font(AppFont.fixedBold(13))
                    .foregroundStyle(IndexScale.labelOnBand(snap.value))
                    .lineLimit(1)
                    .minimumScaleFactor(0.8)
            }
            .frame(width: 128)
            VStack(alignment: .leading, spacing: 4) {
                Text("TAOindex")
                    .font(AppFont.fixedBold(14))
                    .foregroundStyle(.white)
                if let d = snap.dayLine {
                    Text(d).font(AppFont.fixedText(12)).foregroundStyle(Theme.bandMuted)
                }
                if let w = weekLine {
                    Text(w).font(AppFont.fixedText(12)).foregroundStyle(Theme.bandMuted)
                }
                Spacer(minLength: 6)
                Sparkline(values: snap.recent)
                    .frame(height: 38)
                Text("Last \(snap.recent.count) days")
                    .font(AppFont.fixedText(11))
                    .foregroundStyle(Theme.bandMuted)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("TAOindex \(snap.score), \(snap.zone). \(snap.dayLine ?? "")")
    }
}

struct RectangularIndexView: View {
    let snap: IndexSnapshot

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("TAOindex \(snap.score)")
                .font(.headline)
                .widgetAccentableIfAvailable()
            Text(snap.zone)
                .font(.subheadline)
            if let d = snap.dayLine {
                Text(d)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

struct CircularIndexView: View {
    let snap: IndexSnapshot

    var body: some View {
        Gauge(value: min(100, max(0, snap.value)), in: 0...100) {
            Text("TAO")
        } currentValueLabel: {
            Text("\(snap.score)")
        }
        .gaugeStyle(.accessoryCircular)
        .accessibilityLabel("TAOindex \(snap.score), \(snap.zone)")
    }
}

extension View {
    /// widgetAccentable only exists where WidgetKit is linked; the app shows the view plainly.
    @ViewBuilder func widgetAccentableIfAvailable() -> some View {
        #if WIDGET_EXTENSION
        self.widgetAccentable()
        #else
        self
        #endif
    }
}
