import SwiftUI
import MarkdownUI

extension Theme {
    static let margot = Theme()
        .text {
            ForegroundColor(.white)
            FontSize(16)
        }
        .strong {
            FontWeight(.semibold)
        }
        .emphasis {
            FontStyle(.italic)
        }
        .code {
            FontFamilyVariant(.monospaced)
            FontSize(14)
            ForegroundColor(.margotGreen)
            BackgroundColor(Color.white.opacity(0.1))
        }
        .codeBlock { configuration in
            CodeBlockView(
                language: configuration.language,
                code: configuration.content
            )
            .markdownMargin(top: 8, bottom: 8)
        }
        .heading1 { configuration in
            configuration.label
                .markdownTextStyle {
                    FontWeight(.bold)
                    FontSize(24)
                    ForegroundColor(.white)
                }
                .markdownMargin(top: 16, bottom: 8)
        }
        .heading2 { configuration in
            configuration.label
                .markdownTextStyle {
                    FontWeight(.bold)
                    FontSize(20)
                    ForegroundColor(.white)
                }
                .markdownMargin(top: 12, bottom: 6)
        }
        .heading3 { configuration in
            configuration.label
                .markdownTextStyle {
                    FontWeight(.semibold)
                    FontSize(17)
                    ForegroundColor(.white)
                }
                .markdownMargin(top: 8, bottom: 4)
        }
        .listItem { configuration in
            configuration.label
                .markdownMargin(top: 4, bottom: 4)
        }
        .paragraph { configuration in
            configuration.label
                .markdownTextStyle {
                    ForegroundColor(.white)
                }
                .markdownMargin(top: 0, bottom: 8)
        }
        .link {
            ForegroundColor(.margotGreen)
        }
}
