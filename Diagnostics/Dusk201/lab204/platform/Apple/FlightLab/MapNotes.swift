#if os(iOS) || os(macOS)
  import SwiftUI
  import UniformTypeIdentifiers

  enum MarkKind: String, Codable {
    case pin, line, area
    var title: String { self == .pin ? "落针" : self == .line ? "画线" : "圈选" }
    var symbol: String {
      self == .pin ? "mappin.and.ellipse" : self == .line ? "pencil.tip" : "lasso"
    }
    var label: String { self == .pin ? "位置标记" : self == .line ? "线条标注" : "圈选区域" }
    var minimum: Int { self == .pin ? 1 : self == .line ? 2 : 3 }
  }

  struct MapPoint: Codable, Equatable {
    let x, y, z: Double
    var coordinates: String { String(format: "X %.1f   Y %.1f   Z %.1f", x, y, z) }
  }

  struct MapNote: Identifiable, Codable {
    let id: Int
    let kind: MarkKind
    let points: [MapPoint]
    let camera: Camera
    let timeOfDay: String
    var text = ""
    var number: String { String(format: "%02d", id) }
    var label: String {
      text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        ? kind.label : text
    }
    var anchor: MapPoint {
      if kind == .line { return points[points.count / 2] }
      let n = Double(points.count)
      return MapPoint(
        x: points.reduce(0) { $0 + $1.x } / n,
        y: points.reduce(0) { $0 + $1.y } / n,
        z: points.reduce(0) { $0 + $1.z } / n)
    }
  }

  struct NoteBook: Codable {
    var format = "SkyArc.MapNotes/1"
    var map = "Kovik-fused-154"
    var coordinateSystem =
      "SkyArc world metres, +X east, +Y elevation, +Z south. Camera angles in degrees, yaw clockwise from north. Area points form a closed ring. Line points are ordered and open. Missing camera lens defaults to 1x."
    var nextID = 1
    var annotations = [MapNote]()
    mutating func add(_ kind: MarkKind, _ pts: [MapPoint], _ camera: Camera, _ period: String)
      -> Int
    {
      let id = nextID
      annotations.append(
        MapNote(id: id, kind: kind, points: pts, camera: camera, timeOfDay: period))
      nextID += 1
      return id
    }
    func encoded() throws -> Data {
      let e = JSONEncoder()
      e.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
      return try e.encode(self)
    }
  }
  struct ExportNotes: FileDocument {
    static var readableContentTypes: [UTType] { [.json] }
    let data: Data
    init(data: Data) { self.data = data }
    init(_ notes: NoteBook) throws { data = try notes.encoded() }
    init(configuration: ReadConfiguration) throws {
      guard let d = configuration.file.regularFileContents else {
        throw CocoaError(.fileReadCorruptFile)
      }
      data = d
    }
    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
      FileWrapper(regularFileWithContents: data)
    }
  }

  final class NoteStore: ObservableObject {
    private let file: URL
    @Published var error: String?
    @Published private(set) var book = NoteBook()
    private var protected = false
    init(
      folder: URL = URL.applicationSupportDirectory.appendingPathComponent(
        "org.skyarc.flightlab", isDirectory: true)
    ) {
      #if targetEnvironment(simulator)
        let testID = ProcessInfo.processInfo.environment["ATLAS_NOTES_TEST_ID"].flatMap {
          UUID(uuidString: $0)
        }
        let folder =
          testID.map {
            FileManager.default.temporaryDirectory.appendingPathComponent(
              "AtlasNotesTests-" + $0.uuidString)
          } ?? folder
      #endif
      file = folder.appendingPathComponent("MapNotes.json")
      do {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        if FileManager.default.fileExists(atPath: file.path) {
          let b = try JSONDecoder().decode(NoteBook.self, from: Data(contentsOf: file))
          guard b.format == book.format,
            b.map == book.map || ["Kovik-fused-146", "Kovik-fused-147", "Kovik-fused-148", "Kovik-fused-150", "Kovik-fused-152"].contains(b.map),
            b.annotations.allSatisfy({
              $0.id > 0 && $0.id < b.nextID && $0.points.count >= $0.kind.minimum
            }),
            Set(b.annotations.map(\.id)).count == b.annotations.count
          else { throw CocoaError(.fileReadCorruptFile) }
          book = b
          book.map = NoteBook().map
          book.coordinateSystem = NoteBook().coordinateSystem
        }
      } catch {
        protected = true
        self.error = "无法读取原标注，已保护原文件。请导出本次修改后再退出。"
      }
    }
    private func save() {
      guard !protected else { return }
      do {
        try JSONEncoder().encode(book).write(to: file, options: .atomic)
        error = nil
      } catch { self.error = "自动保存失败，请先导出标注。" }
    }
    func insert(_ kind: MarkKind, _ pts: [MapPoint], _ camera: Camera, _ period: String) -> Int {
      let id = book.add(kind, pts, camera, period)
      save()
      return id
    }
    func write(_ id: Int, _ text: String) {
      guard let i = book.annotations.firstIndex(where: { $0.id == id }),
        book.annotations[i].text != text
      else { return }
      book.annotations[i].text = text
      save()
    }
    func remove(_ id: Int) {
      book.annotations.removeAll { $0.id == id }
      save()
    }
    // Persist the candidate in one atomic write. Never reuse an exported ID.
    func clear(_ kind: MarkKind?) -> Bool {
      guard !protected else { return false }
      var candidate = book
      candidate.annotations.removeAll { kind == nil || $0.kind == kind }
      do {
        try JSONEncoder().encode(candidate).write(to: file, options: .atomic)
        book = candidate
        error = nil
        return true
      } catch {
        self.error = "清空失败，原标注已保留。"
        return false
      }
    }
    func find(_ id: Int?) -> MapNote? { book.annotations.first { $0.id == id } }
  }

  extension Camera {
    // Inverse of the Metal map projection. Depth is distance along the optical axis.
    func unproject(_ samples: [Float], aspect: Double) -> [MapPoint]? {
      var result = [MapPoint]()
      for i in stride(from: 0, to: samples.count, by: 3) {
        let d = Double(samples[i + 2])
        guard d > 0 && d.isFinite else { return nil }
        let right = (2 * Double(samples[i]) - 1) * aspect * d * tan(fov / 2)
        let up = (1 - 2 * Double(samples[i + 1])) * d * tan(fov / 2)
        let forward = d * cos(tilt) - up * sin(tilt)
        let p = MapPoint(
          x: x + right * cos(heading) + forward * sin(heading),
          y: y + d * sin(tilt) + up * cos(tilt),
          z: z + right * sin(heading) - forward * cos(heading))
        guard abs(p.x) <= 24576, abs(p.z) <= 24576 else { return nil }
        result.append(p)
      }
      return result
    }
  }

  // The camera is held still for one stroke. Cancelled gestures never add a note.
  struct MarkSurface: View {
    let kind: MarkKind
    let finish: ([CGPoint]) -> Void
    @GestureState private var drawing = false
    @State private var trail = [CGPoint]()
    var body: some View {
      ZStack {
        Color.clear.contentShape(Rectangle())
        if drawing, let p = trail.first {
          if kind != .pin {
            let region = Path { path in
              path.addLines(trail)
              if kind == .area { path.closeSubpath() }
            }
            if kind == .area { region.fill(mint.opacity(0.14)) }
            region.stroke(mint, style: StrokeStyle(lineWidth: 2.7, lineJoin: .round))
          } else {
            Image(systemName: "mappin.circle.fill").font(.system(size: 34)).foregroundStyle(mint)
              .shadow(radius: 3).position(x: p.x, y: p.y - 17)
          }
        }
      }.contentShape(Rectangle())
        .gesture(
          DragGesture(minimumDistance: 0, coordinateSpace: .local)
            .updating($drawing) { _, state, _ in state = true }
            .onChanged { v in
              if kind == .pin {
                trail = [v.location]
                return
              }
              if trail.first != v.startLocation { trail = [v.startLocation] }
              if let q = trail.last, hypot(q.x - v.location.x, q.y - v.location.y) >= 3 {
                trail.append(v.location)
              }
            }.onEnded { v in
              if kind == .pin {
                finish([v.location])
              } else {
                var t = trail.isEmpty ? [v.startLocation] : trail
                if t.last != v.location { t.append(v.location) }
                // Preserve both endpoints, including on long continuous strokes.
                finish(t.count > 512 ? (0..<512).map { t[$0 * (t.count - 1) / 511] } : t)
              }
              trail = []
            }
        )
        #if os(iOS)
          .onChange(of: drawing) { _, active in if !active { trail = [] } }
        #else
          .onChange(of: drawing) { if !$0 { trail = [] } }
        #endif
    }
  }
#endif
