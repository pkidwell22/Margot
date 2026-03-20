import SwiftUI
import WebKit

/// A SwiftUI view that renders a Vega-Lite specification as an interactive chart
struct VegaLiteChartView: View {
    let spec: String

    @State private var isLoading = true
    @State private var hasError = false
    @State private var chartHeight: CGFloat = 300

    var body: some View {
        ZStack {
            VegaLiteWebView(
                spec: spec,
                isLoading: $isLoading,
                hasError: $hasError,
                chartHeight: $chartHeight
            )
            .frame(height: min(chartHeight, 400))
            .clipShape(RoundedRectangle(cornerRadius: 12))

            if isLoading {
                loadingView
            }

            if hasError {
                errorView
            }
        }
        .frame(maxWidth: .infinity)
        .frame(height: min(chartHeight, 400))
    }

    private var loadingView: some View {
        RoundedRectangle(cornerRadius: 12)
            .fill(Color.white.opacity(0.05))
            .overlay {
                VStack(spacing: 12) {
                    ProgressView()
                        .tint(.brandGreen)
                    Text("Loading chart...")
                        .font(.caption)
                        .foregroundStyle(Color.white.opacity(0.5))
                }
            }
    }

    private var errorView: some View {
        RoundedRectangle(cornerRadius: 12)
            .fill(Color.white.opacity(0.05))
            .overlay {
                VStack(spacing: 12) {
                    Image(systemName: "chart.bar.xaxis")
                        .font(.title)
                        .foregroundStyle(Color.white.opacity(0.3))
                    Text("Chart failed to load")
                        .font(.caption)
                        .foregroundStyle(Color.white.opacity(0.5))
                }
            }
    }
}

/// UIViewRepresentable wrapper for WKWebView to render Vega-Lite charts
struct VegaLiteWebView: UIViewRepresentable {
    let spec: String
    @Binding var isLoading: Bool
    @Binding var hasError: Bool
    @Binding var chartHeight: CGFloat

    func makeCoordinator() -> Coordinator {
        Coordinator(self)
    }

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()

        // Add message handler for chart events
        let contentController = configuration.userContentController
        contentController.add(context.coordinator, name: "chartHandler")

        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.navigationDelegate = context.coordinator
        webView.isOpaque = false
        webView.backgroundColor = .clear
        webView.scrollView.backgroundColor = .clear
        webView.scrollView.isScrollEnabled = false

        // Load the chart
        let html = generateHTML(for: spec)
        webView.loadHTMLString(html, baseURL: nil)

        return webView
    }

    func updateUIView(_ webView: WKWebView, context: Context) {
        // Spec changes require reloading
        if context.coordinator.currentSpec != spec {
            context.coordinator.currentSpec = spec
            let html = generateHTML(for: spec)
            webView.loadHTMLString(html, baseURL: nil)
        }
    }

    private func generateHTML(for spec: String) -> String {
        // Apply dark theme to the spec
        let themedSpec = applyDarkTheme(to: spec)

        return """
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <meta name="viewport" content="width=device-width, initial-scale=1">
            <script src="https://cdn.jsdelivr.net/npm/vega@5"></script>
            <script src="https://cdn.jsdelivr.net/npm/vega-lite@5"></script>
            <script src="https://cdn.jsdelivr.net/npm/vega-embed@6"></script>
            <style>
                * {
                    margin: 0;
                    padding: 0;
                    box-sizing: border-box;
                }
                html, body {
                    background: transparent;
                    overflow: hidden;
                    font-family: -apple-system, BlinkMacSystemFont, sans-serif;
                }
                #vis {
                    width: 100%;
                    display: flex;
                    justify-content: center;
                }
                .vega-embed {
                    width: 100% !important;
                }
                .vega-embed .vega-actions {
                    display: none;
                }
            </style>
        </head>
        <body>
            <div id="vis"></div>
            <script>
                const spec = \(themedSpec);

                vegaEmbed('#vis', spec, {
                    renderer: 'svg',
                    actions: false,
                    config: {
                        background: 'transparent',
                        axis: {
                            labelColor: 'rgba(255,255,255,0.7)',
                            titleColor: 'rgba(255,255,255,0.8)',
                            gridColor: 'rgba(255,255,255,0.1)',
                            domainColor: 'rgba(255,255,255,0.2)',
                            tickColor: 'rgba(255,255,255,0.2)'
                        },
                        legend: {
                            labelColor: 'rgba(255,255,255,0.7)',
                            titleColor: 'rgba(255,255,255,0.8)'
                        },
                        title: {
                            color: 'rgba(255,255,255,0.9)'
                        },
                        view: {
                            stroke: 'transparent'
                        }
                    }
                }).then(function(result) {
                    // Get the rendered height and send to Swift
                    setTimeout(function() {
                        const svg = document.querySelector('#vis svg');
                        if (svg) {
                            const height = svg.getBoundingClientRect().height;
                            window.webkit.messageHandlers.chartHandler.postMessage({
                                type: 'loaded',
                                height: height
                            });
                        } else {
                            window.webkit.messageHandlers.chartHandler.postMessage({
                                type: 'loaded',
                                height: 300
                            });
                        }
                    }, 100);
                }).catch(function(error) {
                    console.error('Vega-Lite error:', error);
                    window.webkit.messageHandlers.chartHandler.postMessage({
                        type: 'error',
                        message: error.toString()
                    });
                });
            </script>
        </body>
        </html>
        """
    }

    private func applyDarkTheme(to spec: String) -> String {
        // Parse the spec and add default mark color if not present
        guard let data = spec.data(using: .utf8),
              var json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return spec
        }

        // Set default mark color to neutral white (matches axis labels)
        if var mark = json["mark"] as? [String: Any] {
            if mark["color"] == nil {
                mark["color"] = "rgba(255,255,255,0.7)"
                json["mark"] = mark
            }
        } else if let markType = json["mark"] as? String {
            // Convert string mark to object with color
            json["mark"] = ["type": markType, "color": "rgba(255,255,255,0.7)"]
        }

        // Set background to transparent
        json["background"] = "transparent"

        // Convert back to JSON string
        if let updatedData = try? JSONSerialization.data(withJSONObject: json, options: []),
           let updatedSpec = String(data: updatedData, encoding: .utf8) {
            return updatedSpec
        }

        return spec
    }

    class Coordinator: NSObject, WKNavigationDelegate, WKScriptMessageHandler {
        var parent: VegaLiteWebView
        var currentSpec: String

        init(_ parent: VegaLiteWebView) {
            self.parent = parent
            self.currentSpec = parent.spec
        }

        // MARK: - WKScriptMessageHandler

        func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
            guard let body = message.body as? [String: Any],
                  let type = body["type"] as? String else {
                return
            }

            DispatchQueue.main.async {
                switch type {
                case "loaded":
                    self.parent.isLoading = false
                    if let height = body["height"] as? CGFloat {
                        self.parent.chartHeight = max(height + 20, 200) // Add padding
                    }
                case "error":
                    self.parent.isLoading = false
                    self.parent.hasError = true
                default:
                    break
                }
            }
        }

        // MARK: - WKNavigationDelegate

        func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
            DispatchQueue.main.async {
                self.parent.isLoading = false
                self.parent.hasError = true
            }
        }

        func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
            DispatchQueue.main.async {
                self.parent.isLoading = false
                self.parent.hasError = true
            }
        }
    }
}

#Preview {
    let sampleSpec = """
    {
      "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
      "data": {
        "values": [
          {"date": "2024-01-01", "sessions": 1200},
          {"date": "2024-01-02", "sessions": 1350},
          {"date": "2024-01-03", "sessions": 1100},
          {"date": "2024-01-04", "sessions": 1500},
          {"date": "2024-01-05", "sessions": 1420}
        ]
      },
      "mark": "line",
      "encoding": {
        "x": {"field": "date", "type": "temporal", "title": "Date"},
        "y": {"field": "sessions", "type": "quantitative", "title": "Sessions"}
      },
      "width": "container",
      "height": 200
    }
    """

    VegaLiteChartView(spec: sampleSpec)
        .padding()
        .background(Color.black)
}
