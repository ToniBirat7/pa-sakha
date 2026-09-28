// No console window behind the pill on Windows release builds.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

fn main() {
    pa_sakha_desktop_lib::run()
}
