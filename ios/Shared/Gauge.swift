import SwiftUI

/// The semicircle gauge from taoindex.app. Built from shapes, not Canvas, so widgets can use it too.
struct IndexGauge: View {
    let value: Double
    var showNeedle = true
    var separator: Color = Theme.band
    /// Arc thickness as a share of the gauge width (the website uses 20 of 240).
    var thickness: CGFloat = 0.085

    private var heightShare: CGFloat { 0.5 + thickness * 0.55 }

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width
            let h = geo.size.height
            let lw = w * thickness
            let r = (w - lw) / 2
            let c = CGPoint(x: w / 2, y: lw / 2 + r)
            ZStack {
                ArcShape(center: c, radius: r)
                    .stroke(
                        AngularGradient(stops: IndexScale.gradientStops,
                                        center: UnitPoint(x: c.x / w, y: c.y / max(h, 1)),
                                        startAngle: .degrees(180), endAngle: .degrees(360)),
                        style: StrokeStyle(lineWidth: lw, lineCap: .butt))
                ForEach([24.5, 44.5, 55.5, 75.5], id: \.self) { v in
                    RadialTick(center: c, value: v, inner: r - lw / 2 - 1, outer: r + lw / 2 + 1)
                        .stroke(separator, style: StrokeStyle(lineWidth: max(1.5, lw * 0.12)))
                }
                if showNeedle {
                    RadialTick(center: c, value: value, inner: 0, outer: r * 0.66)
                        .stroke(Color.white, style: StrokeStyle(lineWidth: max(2.5, lw * 0.26), lineCap: .round))
                    Circle()
                        .fill(Color.white)
                        .frame(width: lw * 0.95, height: lw * 0.95)
                        .position(c)
                }
            }
        }
        .aspectRatio(1 / heightShare, contentMode: .fit)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel("TAOindex gauge at \(Int(value.rounded())), \(IndexScale.zone(value))")
    }
}

private func point(_ c: CGPoint, _ value: Double, _ radius: CGFloat) -> CGPoint {
    let a = Double.pi * (1 - min(100, max(0, value)) / 100)
    return CGPoint(x: c.x + radius * CGFloat(cos(a)), y: c.y - radius * CGFloat(sin(a)))
}

struct ArcShape: Shape {
    let center: CGPoint
    let radius: CGFloat

    func path(in rect: CGRect) -> Path {
        var p = Path()
        let pts = stride(from: 0.0, through: 100.0, by: 0.5).map { point(center, $0, radius) }
        p.addLines(pts)
        return p
    }
}

struct RadialTick: Shape {
    let center: CGPoint
    let value: Double
    let inner: CGFloat
    let outer: CGFloat

    func path(in rect: CGRect) -> Path {
        var p = Path()
        p.move(to: point(center, value, inner))
        p.addLine(to: point(center, value, outer))
        return p
    }
}

/// A small line of recent index values on a fixed 0 to 100 scale.
struct Sparkline: View {
    let values: [Double]
    var lineColor: Color = Color.white.opacity(0.75)

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width, h = geo.size.height
            let n = max(values.count - 1, 1)
            let pts = values.enumerated().map { i, v in
                CGPoint(x: w * CGFloat(i) / CGFloat(n), y: h * (1 - CGFloat(min(100, max(0, v))) / 100))
            }
            ZStack {
                Path { p in
                    p.move(to: CGPoint(x: 0, y: h / 2))
                    p.addLine(to: CGPoint(x: w, y: h / 2))
                }
                .stroke(Color.white.opacity(0.18), style: StrokeStyle(lineWidth: 1, dash: [3, 3]))
                Path { p in p.addLines(pts) }
                    .stroke(lineColor, style: StrokeStyle(lineWidth: 2, lineCap: .round, lineJoin: .round))
                if let last = pts.last, let v = values.last {
                    Circle()
                        .fill(IndexScale.color(v))
                        .overlay(Circle().stroke(Theme.band, lineWidth: 2))
                        .frame(width: 9, height: 9)
                        .position(last)
                }
            }
        }
        .accessibilityHidden(true)
    }
}
