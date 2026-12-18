import SwiftUI
import UIKit

// Colours and type, matching taoindex.app.
enum Theme {
    static let band = Color(hex: 0x0b1f4b)
    static let bandRaised = Color(hex: 0x13296a)
    static let bandMuted = Color(hex: 0xa7b5de)
    static let bandLine = Color.white.opacity(0.14)

    static let bg = Color(light: 0xf2f4f9, dark: 0x070f26)
    static let panel = Color(light: 0xffffff, dark: 0x0f1b3d)
    static let ink = Color(light: 0x0b1630, dark: 0xe9edf8)
    static let muted = Color(light: 0x56627f, dark: 0xa1acc9)
    static let line = Color(light: 0xdde3ee, dark: 0x22305a)
    static let acc = Color(light: 0x0a4fe0, dark: 0x6ea8ff)
    static let accSoft = Color(light: 0xe6eeff, dark: 0x16306b)
    static let track = Color(light: 0xe3eefc, dark: 0x1a2a57)
    static let chain = Color(light: 0x1b64be, dark: 0x84b9f3)
    static let chainRest = Color(light: 0x84b9f3, dark: 0x2370cd)
}

extension UIColor {
    convenience init(hex: UInt32, alpha: CGFloat = 1) {
        self.init(red: CGFloat((hex >> 16) & 0xff) / 255,
                  green: CGFloat((hex >> 8) & 0xff) / 255,
                  blue: CGFloat(hex & 0xff) / 255,
                  alpha: alpha)
    }
}

extension Color {
    init(hex: UInt32, opacity: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xff) / 255,
                  green: Double((hex >> 8) & 0xff) / 255,
                  blue: Double(hex & 0xff) / 255,
                  opacity: opacity)
    }

    init(light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { traits in
            traits.userInterfaceStyle == .dark ? UIColor(hex: dark) : UIColor(hex: light)
        })
    }
}

enum AppFont {
    static func display(_ size: CGFloat, _ style: Font.TextStyle = .title) -> Font {
        .custom("RedHatDisplay-ExtraBold", size: size, relativeTo: style)
    }
    static func displayBold(_ size: CGFloat, _ style: Font.TextStyle = .headline) -> Font {
        .custom("RedHatDisplay-Bold", size: size, relativeTo: style)
    }
    static func text(_ size: CGFloat, _ style: Font.TextStyle = .body) -> Font {
        .custom("RedHatText-Regular", size: size, relativeTo: style)
    }
    static func medium(_ size: CGFloat, _ style: Font.TextStyle = .body) -> Font {
        .custom("RedHatText-Medium", size: size, relativeTo: style)
    }
    static func bold(_ size: CGFloat, _ style: Font.TextStyle = .body) -> Font {
        .custom("RedHatText-Bold", size: size, relativeTo: style)
    }
    // Fixed sizes for widgets, which do not scale with Dynamic Type in the same way.
    static func fixedDisplay(_ size: CGFloat) -> Font { .custom("RedHatDisplay-ExtraBold", fixedSize: size) }
    static func fixedBold(_ size: CGFloat) -> Font { .custom("RedHatText-Bold", fixedSize: size) }
    static func fixedText(_ size: CGFloat) -> Font { .custom("RedHatText-Medium", fixedSize: size) }
}

// The index colour scale: bright red for fear, through orange, yellow and white, to bright blue for greed.
enum IndexScale {
    static let stops: [(Double, UInt32)] = [
        (0, 0xff1414), (18, 0xff2a14), (30, 0xff7a00), (42, 0xffd400), (50, 0xffffff),
        (60, 0xa9d4ff), (72, 0x4c93ff), (84, 0x0a5cff), (100, 0x0047ff)
    ]

    static let zones: [(lo: Int, hi: Int, name: String)] = [
        (0, 24, "Extreme fear"), (25, 44, "Fear"), (45, 55, "Neutral"), (56, 75, "Greed"), (76, 100, "Extreme greed")
    ]

    private static func rgb(_ hex: UInt32) -> (Double, Double, Double) {
        (Double((hex >> 16) & 0xff), Double((hex >> 8) & 0xff), Double(hex & 0xff))
    }

    static func color(_ value: Double) -> Color {
        let v = min(100, max(0, value))
        for i in 1..<stops.count {
            let (a, ca) = stops[i - 1]
            let (b, cb) = stops[i]
            if v <= b {
                let t = (v - a) / (b - a)
                let x = rgb(ca), y = rgb(cb)
                return Color(.sRGB,
                             red: (x.0 + (y.0 - x.0) * t) / 255,
                             green: (x.1 + (y.1 - x.1) * t) / 255,
                             blue: (x.2 + (y.2 - x.2) * t) / 255,
                             opacity: 1)
            }
        }
        return Color(hex: stops[stops.count - 1].1)
    }

    static var gradientStops: [Gradient.Stop] {
        stops.map { Gradient.Stop(color: Color(hex: $0.1), location: $0.0 / 100) }
    }

    static func zone(_ value: Double) -> String {
        let v = Int(value.rounded())
        return zones.first { v <= $0.hi }?.name ?? "Extreme greed"
    }

    static func zoneColor(_ z: (lo: Int, hi: Int, name: String)) -> Color {
        color(Double(z.lo + z.hi) / 2)
    }

    // Zone text on the dark band: the brightest blues are hard to read on navy, so they get a lighter blue.
    static func labelOnBand(_ value: Double) -> Color {
        value > 70 ? Color(hex: 0x7fb4ff) : color(value)
    }
}
