import Foundation
import simd

enum SkyWeather: String, CaseIterable {
    case clear, cloud, rain, fog, auto
    var title: String {
        switch self {
        case .clear: return "晴朗"
        case .cloud: return "多云"
        case .rain: return "阵雨"
        case .fog: return "薄雾"
        case .auto: return "自动"
        }
    }
    var icon: String {
        switch self {
        case .clear: return "sun.max.fill"
        case .cloud: return "cloud.fill"
        case .rain: return "cloud.rain.fill"
        case .fog: return "cloud.fog.fill"
        case .auto: return "wind"
        }
    }
    // cloud cover, precipitation, mist
    func value(at seconds: Float) -> V3 {
        switch self {
        case .clear: return V3(0.12,0,0)
        case .cloud: return V3(0.68,0,0.06)
        case .rain: return V3(0.94,1,0.25)
        case .fog: return V3(0.48,0,1)
        case .auto:
            let t = max(0,seconds).truncatingRemainder(dividingBy:180)/45
            let q = min(3,Int(t)), f = t-Float(q)
            let a = Self.allCases[q].value(at:0)
            let b = Self.allCases[(q+1)%4].value(at:0)
            return a+(b-a)*(f*f*(3-2*f))
        }
    }
}

struct Conditions: Equatable {
    var weather = SkyWeather.clear
    var hour: Float = 7
    var cycling = true
    var anchor: Float = 0

    func clock(_ elapsed: Float) -> Float {
        let change = cycling ? max(0,elapsed-anchor)/15 : 0
        return (hour+change).truncatingRemainder(dividingBy:24)
    }
    func formatted(_ elapsed: Float) -> String {
        let minutes = Int(clock(elapsed)*60)
        return String(format:"%02d:%02d",minutes/60,minutes%60)
    }
    mutating func toggleCycle(_ elapsed: Float) {
        hour = clock(elapsed)
        anchor = elapsed
        cycling.toggle()
    }
    mutating func nextTime(_ elapsed: Float) {
        let h = clock(elapsed)
        hour = [Float(6.5),12,17.6,23].first(where:{ $0 > h+0.05 }) ?? 6.5
        anchor = elapsed
    }
    mutating func nextWeather() {
        let list = SkyWeather.allCases
        weather = list[(list.firstIndex(of:weather)!+1)%list.count]
    }
    func light(_ elapsed: Float) -> V4 {
        let a = (clock(elapsed)-6)*Float.pi/12
        let sun = normalize(V3(0.52*cos(a),sin(a),0.84))
        let day = max(0,min(1,(sun.y+0.16)*3.6))
        return V4(sun,day*day*(3-2*day))
    }
}
