package zwriter.previewfixtures;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.event.DropEvent;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;
import org.zkoss.zk.ui.select.annotation.Wire;
import org.zkoss.zul.Div;
import org.zkoss.zul.Label;

/**
 * Composer for {@code preview-fixtures/drag-drop.zul}: a card dropped on a lane moves into it and
 * the status label names the lane, so the image shows that the drop reached the server.
 */
public class DragDropComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;

    @Wire
    private Label status;

    @Listen("onDrop = #todo, #done")
    public void dropped(DropEvent event) {
        Div lane = (Div) event.getTarget();
        Label card = (Label) event.getDragged();
        card.setParent(lane);
        status.setValue(card.getValue() + " dropped in " + lane.getId());
    }
}
