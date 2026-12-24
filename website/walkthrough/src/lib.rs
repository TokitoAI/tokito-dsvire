use eframe::egui;
use tokito_ui::{components::Button, theme, Tokens};
use wasm_bindgen::{prelude::*, JsCast};

const STAGES: [(&str, &str, &str); 3] = [
    (
        "Identify",
        "Start with the exact part",
        "Record the manufacturer, part number, and package before searching the document.",
    ),
    (
        "Retrieve",
        "Find the matching regions",
        "Look for a diagram and table for the requested part and view. Keep the source revision, page, and region with the result.",
    ),
    (
        "Review",
        "Check the evidence before use",
        "Hold for human and calibrated visual verification when the package is ambiguous, views conflict, or required evidence is missing.",
    ),
];

struct Walkthrough {
    selected: usize,
    tokens: Tokens,
}

impl eframe::App for Walkthrough {
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        let frame = egui::Frame::central_panel(ui.style()).inner_margin(egui::Margin::same(16));
        egui::CentralPanel::default().frame(frame).show_inside(ui, |ui| {
            egui::ScrollArea::vertical().show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    for (index, (label, _, _)) in STAGES.iter().enumerate() {
                        if Button::new(label).show(ui, &self.tokens).clicked() {
                            self.selected = index;
                        }
                    }
                });
                ui.add_space(10.0);
                ui.separator();
                ui.add_space(10.0);
                let (_, title, description) = STAGES[self.selected];
                ui.small(format!("Step {} of {}", self.selected + 1, STAGES.len()));
                ui.add_space(2.0);
                ui.heading(title);
                ui.add_space(4.0);
                ui.label(description);
            });
        });
    }
}

#[wasm_bindgen(start)]
pub async fn start() -> Result<(), JsValue> {
    let canvas = web_sys::window()
        .and_then(|window| window.document())
        .and_then(|document| document.get_element_by_id("evidence-walkthrough"))
        .ok_or_else(|| JsValue::from_str("Walkthrough canvas is missing"))?
        .dyn_into::<web_sys::HtmlCanvasElement>()?;

    eframe::WebRunner::new()
        .start(
            canvas,
            eframe::WebOptions::default(),
            Box::new(|context| {
                let tokens = Tokens::dark();
                theme::apply(&context.egui_ctx, &tokens);
                Ok(Box::new(Walkthrough {
                    selected: 0,
                    tokens,
                }))
            }),
        )
        .await
}
