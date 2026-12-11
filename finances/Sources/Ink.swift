import SwiftUI
import PencilKit
import Vision

/// Zone d'écriture PencilKit. Prévient `onPause` quand on arrête d'écrire.
struct InkCanvas: UIViewRepresentable {
    /// Incrémenter pour effacer la zone.
    var clearToken: Int
    var onChange: (PKDrawing) -> Void
    var onPause: (PKDrawing) -> Void

    func makeCoordinator() -> Coordinator { Coordinator(self) }

    func makeUIView(context: Context) -> PKCanvasView {
        let canvas = PKCanvasView()
        canvas.drawingPolicy = .anyInput
        canvas.tool = PKInkingTool(.pen, color: .black, width: 5)
        canvas.backgroundColor = .clear
        canvas.isOpaque = false
        canvas.alwaysBounceVertical = false
        canvas.delegate = context.coordinator
        context.coordinator.lastClearToken = clearToken
        return canvas
    }

    func updateUIView(_ canvas: PKCanvasView, context: Context) {
        context.coordinator.parent = self
        if context.coordinator.lastClearToken != clearToken {
            context.coordinator.lastClearToken = clearToken
            context.coordinator.pending?.cancel()
            canvas.drawing = PKDrawing()
        }
    }

    final class Coordinator: NSObject, PKCanvasViewDelegate {
        var parent: InkCanvas
        var lastClearToken = 0
        var pending: DispatchWorkItem?

        init(_ parent: InkCanvas) { self.parent = parent }

        func canvasViewDrawingDidChange(_ canvasView: PKCanvasView) {
            let drawing = canvasView.drawing
            parent.onChange(drawing)
            pending?.cancel()
            guard !drawing.strokes.isEmpty else { return }
            let work = DispatchWorkItem { [weak self] in self?.parent.onPause(drawing) }
            pending = work
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.9, execute: work)
        }
    }
}

/// Lit l'écriture manuscrite d'un dessin PencilKit (reconnaissance sur l'appareil, hors ligne).
enum InkReader {
    static func image(of drawing: PKDrawing) -> CGImage? {
        guard !drawing.strokes.isEmpty else { return nil }
        let bounds = drawing.bounds.insetBy(dx: -24, dy: -24)
        guard bounds.width > 1, bounds.height > 1 else { return nil }
        var ink = UIImage()
        // Toujours de l'encre noire sur fond blanc, même en mode sombre.
        UITraitCollection(userInterfaceStyle: .light).performAsCurrent {
            ink = drawing.image(from: bounds, scale: 2)
        }
        let format = UIGraphicsImageRendererFormat()
        format.scale = 2
        let rendered = UIGraphicsImageRenderer(size: bounds.size, format: format).image { context in
            UIColor.white.setFill()
            context.fill(CGRect(origin: .zero, size: bounds.size))
            ink.draw(in: CGRect(origin: .zero, size: bounds.size))
        }
        return rendered.cgImage
    }

    static func read(_ drawing: PKDrawing) async -> String {
        guard let cgImage = image(of: drawing) else { return "" }
        return await withCheckedContinuation { continuation in
            DispatchQueue.global(qos: .userInitiated).async {
                let request = VNRecognizeTextRequest()
                request.recognitionLevel = .accurate
                request.recognitionLanguages = ["fr-FR", "en-US"]
                request.usesLanguageCorrection = true
                let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
                try? handler.perform([request])
                let observations = request.results ?? []
                let lines = observations
                    .sorted { a, b in
                        let rowA = Int((1 - a.boundingBox.midY) * 8)
                        let rowB = Int((1 - b.boundingBox.midY) * 8)
                        return rowA == rowB ? a.boundingBox.minX < b.boundingBox.minX : rowA < rowB
                    }
                    .compactMap { $0.topCandidates(1).first?.string }
                continuation.resume(returning: lines.joined(separator: " "))
            }
        }
    }
}

/// Zone d'écriture avec ligne d'écriture, bouton Effacer et lecture automatique.
struct HandwritingPad: View {
    var placeholder: String
    var height: CGFloat = 170
    /// Appelé avec le texte reconnu après chaque pause d'écriture.
    var onRecognized: (String) -> Void
    @Binding var clearToken: Int

    @State private var isEmpty = true
    @State private var isReading = false

    var body: some View {
        ZStack(alignment: .topTrailing) {
            RoundedRectangle(cornerRadius: 18, style: .continuous)
                .fill(Color(.secondarySystemBackground))
            // Ligne d'écriture
            Path { p in
                p.move(to: CGPoint(x: 24, y: height * 0.68))
                p.addLine(to: CGPoint(x: 2000, y: height * 0.68))
            }
            .stroke(Color.secondary.opacity(0.35), style: StrokeStyle(lineWidth: 1.5, dash: [6, 6]))
            .clipped()

            if isEmpty {
                Text(placeholder)
                    .font(.title3)
                    .foregroundStyle(.tertiary)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .allowsHitTesting(false)
            }

            InkCanvas(clearToken: clearToken,
                      onChange: { isEmpty = $0.strokes.isEmpty },
                      onPause: { drawing in
                          isReading = true
                          Task {
                              let text = await InkReader.read(drawing)
                              isReading = false
                              onRecognized(text)
                          }
                      })

            HStack(spacing: 8) {
                if isReading { ProgressView() }
                if !isEmpty {
                    Button {
                        clearToken += 1
                        isEmpty = true
                    } label: {
                        Label("Effacer", systemImage: "eraser")
                            .labelStyle(.iconOnly)
                            .padding(10)
                            .background(.thinMaterial, in: Circle())
                    }
                }
            }
            .padding(10)
        }
        .frame(height: height)
        .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
    }
}
