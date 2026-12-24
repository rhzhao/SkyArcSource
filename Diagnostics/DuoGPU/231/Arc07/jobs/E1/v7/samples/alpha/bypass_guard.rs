fn forbidden() -> [&'static str; 9] {
    [
        "app --duo photos --experiment219 F",
        "app --duo timing --experiment219 F",
        "app --duo stages --experiment219 F",
        "app --duo nora-stages --experiment219 F",
        "app --duo airframe --experiment219 F",
        "app --duo nora --experiment219 A",
        "app --duo photos --experiment219 A --experiment219 FN",
        "app --duo timing --duo nora-photos --experiment219 A",
        "app --duo=nora-photos --experiment219=FN",
    ]
}
