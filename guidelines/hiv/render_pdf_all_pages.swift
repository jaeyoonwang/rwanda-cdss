import AppKit
import PDFKit
import Foundation

let args = CommandLine.arguments
guard args.count >= 4 else {
    print("Usage: render_pdf_all_pages <pdf_path> <output_dir> <dpi>")
    exit(1)
}

let pdfPath = args[1]
let outputDir = args[2]
let dpi = CGFloat(Double(args[3]) ?? 150.0)
let scale = dpi / 72.0

guard let pdf = PDFDocument(url: URL(fileURLWithPath: pdfPath)) else {
    print("ERROR: Could not open PDF at \(pdfPath)")
    exit(1)
}

let outputURL = URL(fileURLWithPath: outputDir)
try? FileManager.default.createDirectory(at: outputURL, withIntermediateDirectories: true)

let pageCount = pdf.pageCount
var pageMap: [String: String] = [:]

for i in 0..<pageCount {
    guard let page = pdf.page(at: i) else { continue }
    let pageNum = i + 1
    let bounds = page.bounds(for: .mediaBox)
    let width = Int(bounds.width * scale)
    let height = Int(bounds.height * scale)

    let colorSpace = CGColorSpaceCreateDeviceRGB()
    guard let ctx = CGContext(
        data: nil,
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: width * 4,
        space: colorSpace,
        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    ) else { continue }

    ctx.setFillColor(red: 1, green: 1, blue: 1, alpha: 1)
    ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
    ctx.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: ctx)

    guard let cgImage = ctx.makeImage() else { continue }

    let nsImage = NSImage(cgImage: cgImage, size: NSSize(width: width, height: height))
    guard let tiffData = nsImage.tiffRepresentation,
          let bitmapRep = NSBitmapImageRep(data: tiffData),
          let jpegData = bitmapRep.representation(using: .jpeg, properties: [.compressionFactor: 0.90]) else { continue }

    let filename = String(format: "page_%03d.jpg", pageNum)
    let filePath = outputURL.appendingPathComponent(filename).path
    try? jpegData.write(to: URL(fileURLWithPath: filePath))

    pageMap["\(pageNum)"] = filePath

    if pageNum % 10 == 0 || pageNum == pageCount {
        print("Rendered \(pageNum)/\(pageCount)")
        fflush(stdout)
    }
}

// Write page map JSON
let jsonData = try! JSONSerialization.data(withJSONObject: pageMap, options: .prettyPrinted)
let mapPath = outputURL.appendingPathComponent("page_image_map.json").path
try! jsonData.write(to: URL(fileURLWithPath: mapPath))

print("DONE: \(pageMap.count) pages → \(outputDir)")
