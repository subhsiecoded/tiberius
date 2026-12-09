"use client";
import { Component } from "react";

export default class PanelBoundary extends Component {
    constructor(props) {
        super(props);
        this.state = { failed: false };
    }

    static getDerivedStateFromError() {
        return { failed: true };
    }

    componentDidCatch(error) {
        console.error(`Tiberius ${this.props.name || "panel"} error`, error);
    }

    render() {
        if (!this.state.failed) return this.props.children;
        return <section className="panel-failed" role="alert">
          <b>{this.props.name ? `The ${this.props.name} hit a problem` : "This panel hit a problem"}</b>
          <p>The rest of Tiberius still works. Reload this panel to try again.</p>
          <button type="button" onClick={() => this.setState({ failed: false })}>Reload panel</button>
        </section>;
    }
}
