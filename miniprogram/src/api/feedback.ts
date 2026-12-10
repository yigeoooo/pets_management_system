interface FeedbackHost { selectComponent(selector: string): any }
export function showFeedback(page: FeedbackHost, content: string, theme = "success") {
  page.selectComponent?.("#feedback")?.setMessage({ content, duration: 2200, icon: true, single: true }, theme);
}
