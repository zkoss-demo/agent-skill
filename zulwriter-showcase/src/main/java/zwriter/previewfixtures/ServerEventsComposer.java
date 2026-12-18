package zwriter.previewfixtures;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.event.InputEvent;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;
import org.zkoss.zk.ui.select.annotation.Wire;
import org.zkoss.zul.Label;

/**
 * Composer for {@code preview-fixtures/server-events.zul}, the fixture for clicks and typing that
 * reach a server handler. Each handler changes a label, so the image shows whether it ran.
 */
public class ServerEventsComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;

    @Wire
    private Label clicked;

    @Wire
    private Label typed;

    @Listen("onClick = #go")
    public void go() {
        clicked.setValue("handled by the composer");
    }

    @Listen("onChange = #name")
    public void nameChanged(InputEvent event) {
        typed.setValue("typed: " + event.getValue());
    }
}
