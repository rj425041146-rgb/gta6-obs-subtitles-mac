import SwiftUI
import AppKit
import AVFoundation
import ScreenCaptureKit

private extension Data {
    mutating func le<T: FixedWidthInteger>(_ value: T) {
        var n = value.littleEndian
        Swift.withUnsafeBytes(of: &n) { append(contentsOf: $0) }
    }
}

final class AudioFeed: NSObject, AVCaptureAudioDataOutputSampleBufferDelegate, SCStreamOutput, SCStreamDelegate {
    let queue = DispatchQueue(label: "local.gamesub.pcm")
    let input: FileHandle
    let report: (String) -> Void
    var capture: AVCaptureSession?
    var stream: SCStream?
    private var lastFormat = ""
    private var lastMeter: UInt64 = 0
    init(_ input: FileHandle, report: @escaping (String) -> Void) {
        self.input = input
        self.report = report
    }
    func startDevice(_ id: String) throws {
        guard let device = AVCaptureDevice.devices(for: .audio).first(where: {$0.uniqueID == id}) else { throw problem("未找到选中的音频设备，请重新连接并刷新") }
        let session = AVCaptureSession()
        let source = try AVCaptureDeviceInput(device: device)
        let sink = AVCaptureAudioDataOutput()
        sink.audioSettings = [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: 48000,
            AVNumberOfChannelsKey: 2, AVLinearPCMIsFloatKey: true, AVLinearPCMBitDepthKey: 32,
            AVLinearPCMIsNonInterleaved: false, AVLinearPCMIsBigEndianKey: false]
        sink.setSampleBufferDelegate(self, queue: queue)
        guard session.canAddInput(source) else { throw problem("音频设备无法打开") }
        session.addInput(source)
        guard session.canAddOutput(sink) else { throw problem("音频设备不支持 PCM 输出") }
        session.addOutput(sink)
        capture = session
        session.startRunning()
    }
    func startOBS() async throws {
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
        guard let display = content.displays.first, let obs = content.applications.first(where: {$0.bundleIdentifier == "com.obsproject.obs-studio"}) else { throw problem("未找到运行中的 OBS Studio") }
        let filter = SCContentFilter(display: display, including: [obs], exceptingWindows: [])
        let config = SCStreamConfiguration()
        config.width = 16; config.height = 16
        config.minimumFrameInterval = CMTime(value: 1, timescale: 1)
        config.capturesAudio = true; config.sampleRate = 48000; config.channelCount = 2
        let s = SCStream(filter: filter, configuration: config, delegate: self)
        try s.addStreamOutput(self, type: .audio, sampleHandlerQueue: queue)
        stream = s
        try await s.startCapture()
    }
    func stop() {
        capture?.stopRunning()
        if let s = stream { s.stopCapture { _ in } }
        queue.async { try? self.input.close() }
    }
    func stream(_ stream: SCStream, didStopWithError error: Error) { report("音频中断：" + error.localizedDescription) }
    func stream(_ stream: SCStream, didOutputSampleBuffer sample: CMSampleBuffer, of type: SCStreamOutputType) {
        if type == .audio { consume(sample) }
    }
    func captureOutput(_ output: AVCaptureOutput, didOutput sample: CMSampleBuffer, from connection: AVCaptureConnection) { consume(sample) }
    private func write(_ type: UInt32, timestamp: UInt64, bytes: Data) throws {
        var packet = Data()
        packet.le(UInt32(0x52534156)); packet.le(type); packet.le(UInt64(1))
        packet.le(timestamp); packet.le(UInt32(bytes.count)); packet.le(UInt32(0))
        packet.append(bytes)
        try input.write(contentsOf: packet)
    }
    func consume(_ sample: CMSampleBuffer) {
        let n = CMSampleBufferGetNumSamples(sample)
        guard n > 0, let desc = CMSampleBufferGetFormatDescription(sample) else { return }
        let format = AVAudioFormat(cmAudioFormatDescription: desc)
        guard format.commonFormat == .pcmFormatFloat32,
              let buf = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(n)) else { return }
        buf.frameLength = AVAudioFrameCount(n)
        guard CMSampleBufferCopyPCMDataIntoAudioBufferList(sample, at: 0, frameCount: Int32(n), into: buf.mutableAudioBufferList) == noErr,
              let samples = buf.floatChannelData else { return }
        let channels = min(2, Int(format.channelCount)), rate = Int(format.sampleRate)
        guard channels > 0, rate > 0 else { return }
        let now = DispatchTime.now().uptimeNanoseconds / 1000
        let start = now - UInt64(n * 1_000_000 / rate)
        let key = "\(rate)/\(channels)"
        do {
            if key != lastFormat {
                let config: [String:Any] = ["protocol":2,"channels":channels,"sample_rate":rate,"sample_format":"f32le","channel_mask":channels == 2 ? 3 : 4]
                try write(1, timestamp: start, bytes: JSONSerialization.data(withJSONObject: config))
                lastFormat = key
            }
            var peak: Float = 0
            let stride = format.isInterleaved ? Int(format.channelCount) : 1
            let batch = 16384 / (channels * 4)
            for first in Swift.stride(from: 0, to: n, by: batch) {
                let end = min(first+batch,n)
                var pcm = [Float]()
                pcm.reserveCapacity((end-first)*channels)
                for i in first..<end {
                    for c in 0..<channels {
                        let v = format.isInterleaved ? samples[0][i*stride+c] : samples[c][i]
                        pcm.append(v); peak = max(peak, abs(v))
                    }
                }
                try write(3, timestamp: start + UInt64(first*1_000_000/rate), bytes: pcm.withUnsafeBytes { Data($0) })
            }
            if now-lastMeter > 500000 {
                lastMeter = now
                report(peak > 0.0001 ? String(format: "输入 %.0f dB", 20*log10(peak)) : "当前输入无声")
            }
        } catch { /* Closing the worker pipe ends the session. */ }
    }
}
func problem(_ text: String) -> NSError {
    NSError(domain:"GameSubMac",code:1,userInfo:[NSLocalizedDescriptionKey:text])
}

final class Model: ObservableObject {
    @Published var options: [(String,String)] = []
    @Published var selection = ""
    @Published var status = "选择采集卡的音频输入，或选 OBS 监听声音。"
    @Published var level = ""
    @Published var caption = ""
    @Published var active = false
    var process: Process?
    var feed: AudioFeed?
    var input: Pipe?
    var observing: NSObjectProtocol?
    let resource = Bundle.main.resourceURL!
    init() {
        signal(SIGPIPE, SIG_IGN)
        refresh()
        observing = NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil, queue: .main) { [weak self] _ in self?.stop() }
    }
    func refresh() {
        options = AVCaptureDevice.devices(for: .audio).map { ($0.uniqueID, $0.localizedName) }
        options.append(("obs","OBS 监听声音"))
        if !options.contains(where: {$0.0 == selection}) {
            selection = options.first(where: {$0.1.range(of:"capture|hdmi|usb",options:.regularExpression.union(.caseInsensitive)) != nil})?.0 ?? "obs"
        }
    }
    func stop() {
        let p = process
        process = nil
        if p?.isRunning == true { p?.terminate() }
        feed?.stop(); feed = nil; input = nil
        active = false; level = ""; caption = ""; status = "已停止"
    }
    func start() {
        guard !active else { return }
        active = true; status = "正在检查字幕库…"; level = ""; caption = ""
        let p = Process(), stdin = Pipe(), stdout = Pipe()
        process = p; input = stdin
        p.executableURL = resource.appendingPathComponent("python/bin/python3.12")
        p.arguments = ["-B","-u",resource.appendingPathComponent("host.py").path]
        var env = ProcessInfo.processInfo.environment
        env.removeValue(forKey:"PYTHONHOME")
        env["PYTHONPATH"] = resource.appendingPathComponent("deps").path
        env["PYTHONNOUSERSITE"] = "1"; env["OPENBLAS_NUM_THREADS"] = "1"; env["OMP_NUM_THREADS"] = "1"
        p.environment = env; p.standardInput = stdin; p.standardOutput = stdout
        do {
            let logs = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/GameSubMac")
            try FileManager.default.createDirectory(at: logs, withIntermediateDirectories:true)
            let file = logs.appendingPathComponent("识别.log")
            try Data().write(to: file); p.standardError = try FileHandle(forWritingTo: file)
            try p.run()
        } catch { stop(); status = error.localizedDescription; return }
        DispatchQueue.global(qos:.userInitiated).async { [weak self] in
            var buffer = Data()
            let handle = stdout.fileHandleForReading
            while true {
                let data = handle.availableData
                if data.isEmpty { break }
                buffer.append(data)
                while let newline = buffer.firstIndex(of:10) {
                    let line = buffer[..<newline]; buffer.removeSubrange(...newline)
                    guard let event = (try? JSONSerialization.jsonObject(with:line)) as? [String:Any], event["event"] as? String != "credit" else { continue }
                    DispatchQueue.main.async { guard self?.process === p else {return}; self?.event(event, process:p) }
                }
            }
            DispatchQueue.main.async {
                guard let self, self.process === p else {return}
                let last = self.status
                self.stop(); self.status = "识别已退出 · " + last
            }
        }
    }
    func event(_ e:[String:Any], process p:Process) {
        switch e["event"] as? String {
        case "progress","error","resource_error":
            status = e["message"] as? String ?? "资源加载失败"
        case "resource_status":
            let issues = e["issues"] as? [[String:Any]] ?? []
            status = "已加载 \(e["loaded"] ?? 0)/4 个字幕库" + (issues.first?["message"].map {" · \($0)"} ?? "")
        case "caption": caption = [e["translation"],e["source"]].compactMap {$0 as? String}.filter {!$0.isEmpty}.joined(separator:"\n")
        case "ready":
            guard let pipe = input else {return}
            let capture = AudioFeed(pipe.fileHandleForWriting) { [weak self] text in
                DispatchQueue.main.async { guard self?.process === p else {return}; self?.level = text }
            }
            feed = capture
            let id = selection
            Task { @MainActor in
                do {
                    if id == "obs" { try await capture.startOBS() }
                    else {
                        guard await AVCaptureDevice.requestAccess(for:.audio) else { throw problem("请在系统设置中允许麦克风访问，再启动识别") }
                        guard self.process === p else {return}
                        try capture.startDevice(id)
                    }
                    if self.process !== p { capture.stop() }
                } catch { if self.process === p { self.stop(); self.status = error.localizedDescription } }
            }
        default: break
        }
    }
}
@main struct GameSubApp: App {
    @StateObject private var model = Model()
    var body: some Scene {
        Window("GTA 6 · 游戏字幕", id:"main") {
            VStack(alignment:.leading, spacing:16) {
                Text("GTA 6 游戏字幕").font(.title.bold())
                HStack {
                    Picker("音频来源", selection:$model.selection) {
                        ForEach(model.options,id:\.0) { Text($0.1).tag($0.0) }
                    }.disabled(model.active)
                    Button("刷新"){model.refresh()}.disabled(model.active)
                }
                if model.selection == "obs" {
                    Text("OBS 的「高级音频属性」中需为采集卡开启音频监听。也可直接选择采集卡的 USB 音频。").font(.callout)
                }
                HStack {
                    Button(model.active ? "停止" : "启动字幕"){if model.active {model.stop()} else {model.start()}}.keyboardShortcut(.defaultAction)
                    Text(model.level).foregroundStyle(.secondary)
                }
                Text(model.status).font(.callout).textSelection(.enabled)
                Divider()
                Text("OBS 浏览器源").font(.headline)
                HStack {
                    Text("http://127.0.0.1:8765/").textSelection(.enabled)
                    Button("复制地址"){NSPasteboard.general.clearContents(); NSPasteboard.general.setString("http://127.0.0.1:8765/",forType:.string)}
                }
                Text("将浏览器源放在采集卡画面上方，宽高设为 OBS 画布尺寸。").font(.callout)
                if !model.caption.isEmpty { Divider(); Text(model.caption).textSelection(.enabled) }
            }.padding(24).frame(minWidth:530,minHeight:300)
            .onDisappear {model.stop()}
        }.windowResizability(.contentSize)
    }
}
